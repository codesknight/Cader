"""Fine-tune P3.16 CTC with true plot crops and rehearsal of older training data."""

import argparse
import json
import random
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

from . import cad_sequence as seq
from .cad_print_data import crop, group, inventory
from .cad_sequence_train import batch, training, validate, validation


def loaded_network(torch, weights, extra):
    nn = torch.nn
    layers = []
    for i, (kernel, bias) in enumerate(zip(weights[::2], weights[1::2], strict=True)):
        last = i == len(seq.LAYERS)
        size = kernel.shape[0] + (extra if last else 0)
        layer = nn.Conv2d(
            kernel.shape[1], size, kernel.shape[2:], padding=(int(i < 4), int(not last))
        )
        with torch.no_grad():
            layer.weight[: len(kernel)].copy_(torch.from_numpy(kernel.copy()))
            layer.bias[: len(bias)].copy_(torch.from_numpy(bias.copy()))
            if last and extra:
                layer.weight[len(kernel) :].mul_(0.1).add_(
                    layer.weight[1 : len(kernel)].mean(dim=0)
                )
                layer.bias[len(kernel) :].fill_(float(bias[1:].mean()))
        layers.append(layer)
        if not last:
            layers.append(nn.ReLU())
            if i < 3:
                layers.append(nn.MaxPool2d((2, 2 if i == 0 else 1)))
    return nn.Sequential(*layers)


def samples(root):
    items, signature = inventory(root)
    singles = defaultdict(list)
    real = []
    dev = []
    for part, row in items:
        if part == "validation":
            continue
        image = crop(root, row)
        text = row["text"]
        if part == "development":
            dev.append((image, text))
        elif len(text) > 1:
            real.append((image, text, []))
        else:
            singles[row["style"], row["height"]].append((image, text, [(0, image.shape[1])]))
    return singles, real, dev, signature


def concatenate(singles, rng):
    """Fit only: assemble new strings from real single-glyph ink, with zero to 20% spacing."""
    for values in singles.values():
        pool = values.copy()
        rng.shuffle(pool)
        while len(pool) > 1:
            chars = [pool.pop() for _ in range(min(len(pool), rng.randint(2, 7)))]
            text = "".join(c for _, c, _ in chars)
            if group(text) != "fit":
                continue
            h = max(im.shape[0] for im, _, _ in chars)
            gap = rng.randint(0, max(1, h // 5))
            w = sum(im.shape[1] for im, _, _ in chars) + gap * (len(chars) - 1)
            line = np.zeros((h, w), np.uint8)
            boxes = []
            x = 0
            for im, _, _ in chars:
                r = x + im.shape[1]
                line[-im.shape[0] :, x:r] = im
                boxes.append((x, r))
                x = r + gap
            yield line, text, boxes


def freeze_score(metrics):
    return 5 * metrics.get("print", 0) + sum(metrics.get(k, 0) for k in ("clean", "line", "mixed"))


def fit(cad, old, out, epochs):
    import torch

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    torch.cuda.set_per_process_memory_fraction(0.32)
    torch.manual_seed(317)
    rng = random.Random(317)
    cv2.setNumThreads(1)
    out.mkdir(parents=True, exist_ok=False)
    weights, meta = seq.current()
    singles, real, dev, signature = samples(cad)
    all_chars = [v for values in singles.values() for v in values]
    extra = "".join(sorted(set("".join(c for _, c, _ in all_chars + real)) - set(meta["alphabet"])))
    alphabet = meta["alphabet"] + extra
    code = {c: i + 1 for i, c in enumerate(alphabet)}
    synth, clean, mixed = training(old)
    validate_on = validation(old)
    for im, text in dev:
        pixels, n, _, _ = seq.prepare(im)
        validate_on.append((pixels, n, text, "print"))
    device = "cuda"
    net = loaded_network(torch, weights, len(extra)).to(device)
    optim = torch.optim.AdamW(
        [
            dict(params=net[:-1].parameters(), lr=0.00018),
            dict(params=net[-1].parameters(), lr=0.002),
        ],
        weight_decay=0.001,
    )
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optim, T_max=epochs, eta_min=0.00002)
    ctc_fn = torch.nn.CTCLoss(zero_infinity=True)
    best = -1
    print("print", len(all_chars), len(real), len(dev), "added classes", len(extra), flush=True)
    for epoch in range(epochs):
        start = time.monotonic()
        net.train()
        generated = list(concatenate(singles, rng))
        rows = (
            generated
            + real * 4
            + rng.sample(all_chars, 1100)
            + rng.sample(clean, 740)
            + rng.sample(mixed, 240)
        )
        rows.extend(g[epoch % 4] for g in rng.sample(synth, 820))
        rng.shuffle(rows)
        losses = []
        for i in range(0, len(rows) - 16, 64):
            x, frames, ids, lengths, sizes = batch(rows[i : i + 64], code, rng)
            x = torch.from_numpy(x).to(device).float() / 255
            y = net(x[:, None])[:, :, 0, :]
            aux = torch.nn.functional.cross_entropy(
                y, torch.from_numpy(frames).to(device), ignore_index=-1
            )
            ctc = ctc_fn(
                y.permute(2, 0, 1).log_softmax(-1), torch.tensor(ids, device=device), lengths, sizes
            )
            loss = ctc + 0.45 * aux
            optim.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 4)
            optim.step()
            losses.append(float(loss.detach()))
        scheduler.step()
        net.eval()
        record = validate(torch, net, validate_on, alphabet, device)
        score = freeze_score(record)
        line = dict(
            epoch=epoch + 1,
            score=score,
            metrics=record,
            loss=np.mean(losses),
            generated=len(generated),
            seconds=round(time.monotonic() - start, 2),
        )
        print(line, flush=True)
        with (out / "history.jsonl").open("a") as stream:
            stream.write(json.dumps(line) + "\n")
        if score > best:
            best = score
            state = dict(
                meta,
                alphabet=alphabet,
                score=1.0,
                margin=1.0,
                epoch=epoch + 1,
                base=seq.PINNED_SHA256,
                prints=signature,
            )
            arrays = [v.detach().cpu().numpy() for v in net.parameters()]
            (out / "best.bin").write_bytes(seq.encode(arrays, state))
            with torch.no_grad():
                image = x[:3, None]
                expected = net(image)[:, :, 0, :].transpose(1, 2)
                np.savez(
                    out / "parity.npz", sample=image.cpu().numpy(), expected=expected.cpu().numpy()
                )
    print("complete", best, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("cad", "old", "out"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--epochs", type=int, default=18)
    args = parser.parse_args()
    fit(args.cad, args.old, args.out, args.epochs)
