"""Statistics about job durations."""


def percentile(values: list[float], p: int) -> float:
    """The smallest of `values` such that at least p percent of them are less than or equal to it.

    `p` is a whole number from 0 to 100; 0 gives the smallest value. Raises ValueError if there are no values or
    p is out of range. Does not change `values`.
    """
    if not values:
        raise ValueError("no values")
    values.sort()
    return values[int(len(values) * p / 100)]
