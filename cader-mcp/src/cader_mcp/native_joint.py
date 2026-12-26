"""Two orthogonal-grid wire ends returning to one independently witnessed point."""


def validate_joint(arms, target, limit):
    """Require two different approach rays. The caller verifies pin ownership and clearance."""
    if len(arms) != 2:
        raise ValueError("expected exactly two arms at the marked pin")
    directions = set()
    for fixed, tip in arms:
        # Work on the original coordinates (including Decimal for native schematic XML).
        axis = int(fixed[0] == tip[0])
        if any(fixed[j] != tip[j] or tip[j] != target[j] for j in range(len(target)) if j != axis):
            raise ValueError("off-axis joint")
        length = tip[axis] - fixed[axis]
        delta = target[axis] - tip[axis]
        if length * delta <= 0 or abs(delta) > min(limit, abs(length) / 4):
            raise ValueError("invalid joint extension")
        directions.add((axis, delta > 0))
    if len(directions) != 2:
        raise ValueError("overlapping joint arms")
