"""GET /v1/findings: the open-data finding, the supply sentence and the how-right-are-we scorecard.

Read-only. Serves data/processed/findings.json as written by `python -m src.pipeline.findings`, with the
template-only block left out. Everything in it is an aggregate by 1 km grid cell or a headline number.
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

router = APIRouter()
_CACHE: dict[str, tuple[float, dict]] = {}


def _load(path: Path) -> dict:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        raise HTTPException(503, "findings.json is not available in this data build; "
                                 "run python -m src.pipeline.findings") from None
    key = str(path)
    hit = _CACHE.get(key)
    if hit and hit[0] == mtime:
        return hit[1]
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc.pop("template_numbers", None)
    _CACHE[key] = (mtime, doc)
    return doc


@router.get("/v1/findings")
def findings(request: Request):
    s = request.app.state.s
    return {"data_version": s.version, **_load(Path(s.processed) / "findings.json")}
