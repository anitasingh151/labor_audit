import math
import os

DEFAULT_THRESHOLD = 5  # backward-compatible default when no threshold is supplied


def _load_threshold() -> float:
    """
    Project threshold (% complete threshold for projections).

    Supplied per run by the Playwright automation via the PROJECT_THRESHOLD
    environment variable (company's companyCredential.project_threshold).
    Falls back to DEFAULT_THRESHOLD when it is not set; raises a clear error
    when it is set but not a valid non-negative number.
    """
    raw = os.getenv("PROJECT_THRESHOLD")
    if raw is None or raw.strip() == "":
        return DEFAULT_THRESHOLD
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"Invalid PROJECT_THRESHOLD {raw!r}: must be a number") from None
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"Invalid PROJECT_THRESHOLD {raw!r}: must be a non-negative number")
    return value


THRESHOLD = _load_threshold()  # % complete threshold for projections
TOLERANCE = 0.01    # numeric comparison tolerance for comparisons
json_filepath = "Copyresponse.json"  # Path to the labor JSON file
