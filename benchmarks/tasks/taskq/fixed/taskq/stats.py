def percentile(values, p):
    if not values or not 0 <= p <= 100:
        raise ValueError("no values, or p out of range")
    return sorted(values)[max(-(-len(values) * p // 100) - 1, 0)]
