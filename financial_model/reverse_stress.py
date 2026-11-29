"""Bounded search along a USER-DEFINED path, not a macroeconomic cliff estimate."""
def first_breach(evaluate, threshold, max_severity, steps=1000, tolerance=1e-6):
    if max_severity <= 0 or steps < 1 or tolerance <= 0:
        raise ValueError('Search bounds, steps and tolerance must be positive')
    if evaluate(0) <= threshold:
        return {'status': 'already_breached', 'severity': 0.0}
    previous = 0.0
    for i in range(1, steps + 1):
        current = max_severity * i / steps
        if evaluate(current) <= threshold:
            low, high = previous, current
            while high - low > tolerance:
                mid = (low + high) / 2
                if evaluate(mid) <= threshold:
                    high = mid
                else:
                    low = mid
            return {'status': 'breached', 'severity': high,
                    'minimum_cet1_ratio': evaluate(high)}
        previous = current
    return {'status': 'no_breach_in_bounds', 'severity': None}
