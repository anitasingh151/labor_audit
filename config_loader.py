"""
Per-run company configuration, supplied by the Playwright automation.

Playwright writes a small JSON file for the company it selected and passes its
path via ``--company-config``. This module is the only place that reads and
validates it. It returns an immutable ``CompanyConfig`` that is handed down
explicitly (no module-level state), so one run can never see another run's
company settings.

Expected file (only these fields; no credentials are ever sent):

    {
      "schema_version": 1,
      "company": {"id": 24, "code": "KLE"},
      "settings": {"project_threshold": 5, "cost_per_hour": 0}
    }

``company.id``, ``company.code`` and ``settings.project_threshold`` are
required. ``settings.cost_per_hour`` is optional (may be null).
"""
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Tuple

SUPPORTED_SCHEMA_VERSION = 1


class CompanyConfigError(ValueError):
    """Raised for a missing, malformed or mismatching company configuration."""


@dataclass(frozen=True)
class CompanyConfig:
    company_id: int
    company_codes: Tuple[str, ...]  # companyCredential.company_code may hold several, comma separated
    project_threshold: float
    cost_per_hour: Optional[float]

    @property
    def company_code(self) -> str:
        return self.company_codes[0]

    def summary(self) -> str:
        cph = "n/a" if self.cost_per_hour is None else f"{self.cost_per_hour:g}"
        return (
            f"company_id={self.company_id}, company_code={','.join(self.company_codes)}, "
            f"project_threshold={self.project_threshold:g}, cost_per_hour={cph}"
        )


def _require(section: dict, key: str, where: str):
    if not isinstance(section, dict) or key not in section or section[key] is None:
        raise CompanyConfigError(f"Company config is missing required field '{where}.{key}'")
    return section[key]


def _number(value, name: str, *, non_negative: bool = True) -> float:
    if isinstance(value, bool):
        raise CompanyConfigError(f"Company config field '{name}' must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise CompanyConfigError(f"Company config field '{name}' must be a number, got {value!r}") from None
    if not math.isfinite(number) or (non_negative and number < 0):
        raise CompanyConfigError(
            f"Company config field '{name}' must be a{' non-negative' if non_negative else ''} number, got {value!r}"
        )
    return number


def parse_codes(raw) -> Tuple[str, ...]:
    return tuple(c.upper() for c in re.split(r"[,\s]+", str(raw)) if c.strip())


def load_company_config(path) -> CompanyConfig:
    """Read and validate the company config file; raise CompanyConfigError on any problem."""
    p = Path(path)
    if not p.is_file():
        raise CompanyConfigError(f"Company config file not found: {p}")
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CompanyConfigError(f"Company config file is not valid JSON ({p}): {exc}") from None
    if not isinstance(raw, dict):
        raise CompanyConfigError(f"Company config must be a JSON object ({p})")

    version = raw.get("schema_version", SUPPORTED_SCHEMA_VERSION)
    if version != SUPPORTED_SCHEMA_VERSION:
        raise CompanyConfigError(
            f"Unsupported company config schema_version {version!r} (expected {SUPPORTED_SCHEMA_VERSION})"
        )

    company = raw.get("company")
    settings = raw.get("settings")
    if not isinstance(company, dict):
        raise CompanyConfigError("Company config is missing required section 'company'")
    if not isinstance(settings, dict):
        raise CompanyConfigError("Company config is missing required section 'settings'")

    company_id = _number(_require(company, "id", "company"), "company.id")
    if company_id != int(company_id):
        raise CompanyConfigError(f"Company config field 'company.id' must be an integer, got {company['id']!r}")

    codes = parse_codes(_require(company, "code", "company"))
    if not codes:
        raise CompanyConfigError("Company config field 'company.code' is empty")

    threshold = _number(_require(settings, "project_threshold", "settings"), "settings.project_threshold")

    cph_raw = settings.get("cost_per_hour")
    cost_per_hour = None if cph_raw is None else _number(cph_raw, "settings.cost_per_hour")

    return CompanyConfig(
        company_id=int(company_id),
        company_codes=codes,
        project_threshold=threshold,
        cost_per_hour=cost_per_hour,
    )


def verify_codes_match(config: CompanyConfig, found_codes: Iterable, source: str) -> None:
    """
    Stop if ``source`` (e.g. the Excel 'Company Code' column or the input folder)
    names a company other than the one this config belongs to.
    """
    found = {str(c).strip().upper() for c in found_codes if c is not None and str(c).strip() and str(c) != "nan"}
    unexpected = sorted(found - set(config.company_codes))
    if unexpected:
        raise CompanyConfigError(
            f"Company mismatch: {source} refers to {', '.join(unexpected)}, but the company config "
            f"is for {','.join(config.company_codes)} (company_id={config.company_id})."
        )
