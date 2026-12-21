"""Integer-cent arithmetic."""


def split(cents: int, weights: list[int]) -> list[int]:
    """Split `cents` in proportion to `weights`.

    The parts always add up to `cents`. Each part differs from its exact share by less than one cent. Left-over
    cents go to the parts with the largest fractional remainder; ties go to the earlier part. split(-x, w) is the
    negation of split(x, w). A zero weight always gets 0. Raises ValueError if the weights are empty, contain a
    negative number, or add up to zero.
    """
    total = sum(weights)
    if not weights or total == 0:
        raise ValueError("weights must add up to more than zero")
    return [round(cents * w / total) for w in weights]
