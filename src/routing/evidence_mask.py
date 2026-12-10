"""The evidence mask: one rule for "do we know enough to show a crowding level here?".

A planner or API cell (route stretch x window) is MASKED, and shown as No data, when
  - no bus ran there (buses = 0 or unknown): dividing riders by zero buses is not a crowd, or
  - fewer than T_SHOW tickets were seen: a quiet count with no rider behind it is not "seats".
Evidence is firm (`many_tickets`) only from T_FIRM tickets; below that a shown level is at best `rough`.
The thresholds are team choices (`src/pipeline/config.py`), not measurements.

Everything works on scalars, numpy arrays and pandas Series alike.
"""
from __future__ import annotations

import numpy as np

from src.pipeline.config import T_FIRM, T_SHOW

NO_DATA = "no_data"


def _arr(x):
    return np.asarray(x, dtype=float)


def is_masked(tickets, buses):
    """True where the cell must be shown as No data (NaN tickets or buses count as unknown)."""
    t, b = _arr(tickets), _arr(buses)
    with np.errstate(invalid="ignore"):
        out = np.isnan(t) | np.isnan(b) | (b <= 0) | (t < T_SHOW)
    return bool(out) if out.ndim == 0 else out


def is_firm_ok(tickets):
    """True where there are enough tickets for firm evidence."""
    t = _arr(tickets)
    with np.errstate(invalid="ignore"):
        out = t >= T_FIRM
    return bool(out) if out.ndim == 0 else out


def mask_level_evidence(level, evidence, tickets, buses):
    """(level, evidence) after the mask: masked cells become ("no_data", "none"); unmasked cells keep their
    level, and "many_tickets" is downgraded to "rough" below T_FIRM tickets."""
    m = is_masked(tickets, buses)
    firm = is_firm_ok(tickets)
    if np.ndim(m) == 0:
        if m:
            return NO_DATA, "none"
        return level, ("rough" if evidence == "many_tickets" and not firm else evidence)
    lv = np.where(m, NO_DATA, np.asarray(level, dtype=object))
    ev = np.asarray(evidence, dtype=object)
    ev = np.where(m, "none", np.where((ev == "many_tickets") & ~firm, "rough", ev))
    return lv, ev


def mask_frame(df):
    """Copy of a stretch_crowding frame (columns level, evidence, tickets, buses, people_*) with the mask applied.
    Masked cells lose their people numbers too: they are not a measurement."""
    out = df.copy()
    m = is_masked(out["tickets"].to_numpy(), out["buses"].to_numpy())
    lv, ev = mask_level_evidence(out["level"].to_numpy(dtype=object), out["evidence"].to_numpy(dtype=object),
                                 out["tickets"].to_numpy(), out["buses"].to_numpy())
    out["level"], out["evidence"] = lv, ev
    for c in ("people_low", "people_mid", "people_high"):
        if c in out:
            out[c] = out[c].where(~m)
    return out
