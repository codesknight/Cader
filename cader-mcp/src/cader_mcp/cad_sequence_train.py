"""Offline only. Use the local training environment; inference never imports torch."""

import argparse
import json
import random
import time
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

from .cad_sequence import LAYERS, WIDTH, collapse, encode, prepare
from .cad_sequence_data import sha, source


def upright(row, image):
    turn = row["angle_deg"] // 90
    h, w = image.shape
    boxes = []
    for char in row["chars"]:
        x, y, r, b = char["box"]
        boxes.append(((x, r), (h - b, h - y), (w - r, w - x), (y, b))[turn])
    return np.ascontiguousarray(np.rot90(image, -turn)), row["text"], boxes


def training(folder):
    synthetic = defaultdict(list)
    clean = []
    mixed = []
    for mode, row, image in source(folder, "train"):
        if mode == "line":
            synthetic[row["sequence"]].append(upright(row, image))
        else:
            item = (np.ascontiguousarray(np.rot90(image, -row["turn"])), row["value"], [])
            (mixed if mode == "mixed" else clean).append(item)
    for values in synthetic.values():
        image, text, boxes = values[0]
        if len(values) != 4 or not all(
            np.array_equal(image, v[0]) and (text, boxes) == v[1:] for v in values
        ):
            raise ValueError("inconsistent training orientations")
    return list(synthetic.values()), clean, mixed


def regroup(items, rng):
    """Break the fixed line order, retaining true glyph boundaries."""
    buckets = defaultdict(list)
    for img, text, boxes in items:
        for c, (x, r) in zip(text, boxes, strict=True):
            buckets[img.shape[0]].append((c, img[:, x:r]))
    for h, chars in buckets.items():
        rng.shuffle(chars)
        while len(chars) >= 2:
            seq = [chars.pop() for _ in range(min(len(chars), rng.randint(2, 8)))]
            gap = rng.randint(0, max(1, h // 5))
            line = np.zeros((h, sum(m.shape[1] for c, m in seq) + gap * (len(seq) - 1)), np.uint8)
            x = 0
            boxes = []
            for _, glyph in seq:
                r = x + glyph.shape[1]
                line[:, x:r] = glyph
                boxes.append((x, r))
                x = r + gap
            yield line, "".join(c for c, _ in seq), boxes


def frame_targets(boxes, ids, left, scale, length):
    target = np.full(WIDTH // 2, -1, np.int64)
    if boxes:
        target[:length] = 0
        for (x, r), token in zip(boxes, ids, strict=True):
            center = 2 + ((x + r) / 2 - left) * scale / 2
            radius = (r - x) * scale * 0.12
            lo = min(int(center), round(center - radius))
            hi = max(int(center) + 1, round(center + radius))
            target[lo:hi] = token
    return target


def batch(samples, code, rng):
    xs = []
    ids = []
    lengths = []
    sizes = []
    targets = []
    for img, text, boxes in samples:
        item = prepare(img, rng.uniform(0.84, 1.16))
        if item is None:
            continue
        x, n, left, scale = item
        if len(text) * 2 > n:
            continue
        tokens = [code[c] for c in text]
        if rng.random() < 0.2:
            x = (x > rng.randint(67, 163)).astype(np.uint8) * 255
        xs.append(x)
        targets.append(frame_targets(boxes, tokens, left, scale, n))
        ids.extend(tokens)
        lengths.append(n)
        sizes.append(len(text))
    return np.stack(xs), np.stack(targets), ids, lengths, sizes


def network(torch, classes):
    nn = torch.nn
    layers = []
    c = 1
    for i, (out, h, w) in enumerate(LAYERS):
        layers.extend(
            [
                nn.Conv2d(c, out, (h, w), padding=(int(i < 4), 1), bias=False),
                nn.BatchNorm2d(out),
                nn.ReLU(),
            ]
        )
        if i < 3:
            layers.append(nn.MaxPool2d((2, 2 if i == 0 else 1)))
        c = out
    layers.append(nn.Conv2d(c, classes + 1, 1))
    return nn.Sequential(*layers)


def weights(torch, model):
    result = []
    for i, layer in enumerate(model):
        if isinstance(layer, torch.nn.Conv2d):
            if layer.bias is None:
                layer = torch.nn.utils.fusion.fuse_conv_bn_eval(layer, model[i + 1])
            result.extend([layer.weight.detach().cpu().numpy(), layer.bias.detach().cpu().numpy()])
    return result


def validation(folder):
    dev = []
    for kind, row, img in source(folder, "development"):
        if kind == "line":
            if row["angle_deg"] != 0:
                continue
            text = row["text"]
        else:
            img = np.ascontiguousarray(np.rot90(img, -row["turn"]))
            text = row["value"]
        item = prepare(img)
        if item is not None:
            dev.append((item[0], item[1], text, kind))
    return dev


def validate(torch, model, dev, alphabet, device):
    scores = Counter()
    with torch.no_grad():
        for i in range(0, len(dev), 64):
            rows = dev[i : i + 64]
            x = torch.from_numpy(np.stack([s[0] for s in rows])).to(device).float() / 255
            output = model(x[:, None])[:, :, 0, :].transpose(1, 2).cpu().numpy()
            for preds, (_, n, truth, mode) in zip(output, rows, strict=True):
                result = collapse(preds[:n], alphabet)
                scores[mode] += int(result is not None and result["text"] == truth)
    return dict(scores)


def train(folder, out, epochs, device):
    import torch

    cv2.setNumThreads(1)
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    torch.manual_seed(315)
    rng = random.Random(315)
    if device == "cuda":
        torch.cuda.set_per_process_memory_fraction(0.32)
        torch.backends.cudnn.allow_tf32 = True
    out.mkdir(parents=True, exist_ok=False)
    syn, clean, mixed = training(folder)
    alphabet = "".join(sorted({c for _, s, _ in [*(g[0] for g in syn), *clean, *mixed] for c in s}))
    code = {c: i + 1 for i, c in enumerate(alphabet)}
    dev = validation(folder)
    print(len(syn), len(clean), len(mixed), len(alphabet), len(dev), torch.__version__, flush=True)
    model = network(torch, len(alphabet)).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.003)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs, eta_min=0.00015)
    loss_fn = torch.nn.CTCLoss(zero_infinity=True)
    best = -1
    inputs = sha((folder / "annotations/manifest.json").read_bytes())
    for epoch in range(epochs):
        start = time.time()
        model.train()
        sampled = [g[epoch % 4] for g in syn]
        rows = sampled + list(regroup(sampled, rng)) + clean + rng.sample(mixed, 300)
        rng.shuffle(rows)
        losses = []
        for i in range(0, len(rows) - 16, 64):
            x, guide, ids, lengths, sizes = batch(rows[i : i + 64], code, rng)
            x = torch.from_numpy(x).to(device).float() / 255
            y = model(x[:, None])[:, :, 0, :]
            guide = torch.from_numpy(guide).to(device)
            aux = torch.nn.functional.cross_entropy(y, guide, ignore_index=-1)
            ctc = loss_fn(
                y.permute(2, 0, 1).log_softmax(-1), torch.tensor(ids, device=device), lengths, sizes
            )
            loss = aux * (2 if epoch < 4 else 0.6) + ctc * (0.3 if epoch < 2 else 1)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5)
            optimizer.step()
            losses.append([float(ctc.detach()), float(aux.detach())])
        schedule.step()
        model.eval()
        scores = validate(torch, model, dev, alphabet, device)
        record = dict(
            epoch=epoch + 1,
            loss=np.mean(losses, axis=0).tolist(),
            development=scores,
            seconds=round(time.time() - start, 2),
        )
        print(record, flush=True)
        with (out / "history.jsonl").open("a") as stream:
            stream.write(json.dumps(record) + "\n")
        if sum(scores.values()) > best:
            best = sum(scores.values())
            raw = encode(
                weights(torch, model),
                dict(alphabet=alphabet, score=1.0, margin=1.0, annotations=inputs, epoch=epoch + 1),
            )
            (out / "best.bin").write_bytes(raw)
            with torch.no_grad():
                sample = x[:3, None]
                output = model(sample)[:, :, 0, :].transpose(1, 2)
                np.savez(
                    out / "parity.npz", sample=sample.cpu().numpy(), expected=output.cpu().numpy()
                )
    print("complete", best, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    parser.add_argument("--epochs", type=int, default=36)
    args = parser.parse_args()
    train(args.folder, args.out, args.epochs, args.device)
