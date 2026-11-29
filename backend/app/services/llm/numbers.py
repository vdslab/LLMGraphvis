"""Numeric checks shared by every control the model declares."""

import math


def is_valid_number(value, minimum=None, maximum=None, step=None) -> bool:
    """A finite, non-boolean number inside the bounds and on the step grid.

    The step grid starts at `minimum` (or 0). Shared by questions
    (`inputs.py`) and tuning panels (`tuning/`), whose controls obey one contract.
    """
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    if not math.isfinite(value):
        return False
    if minimum is not None and value < minimum:
        return False
    if maximum is not None and value > maximum:
        return False
    if step is not None:
        steps = (value - (minimum or 0)) / step
        return math.isclose(steps, round(steps), abs_tol=1e-8)
    return True
