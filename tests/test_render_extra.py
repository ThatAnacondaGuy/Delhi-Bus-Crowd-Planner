"""render.extra_numbers: the finals outputs feed the document templates, and are optional."""
import json

from src.pipeline import render


def test_nothing_present_gives_nothing(tmp_path):
    assert render.extra_numbers(tmp_path) == {}


def test_findings_and_evidence_numbers_are_merged(tmp_path):
    (tmp_path / "findings.json").write_text(json.dumps({"template_numbers": {"wp_ranked_cells": 7}}))
    (tmp_path / "evidence_report.json").write_text(json.dumps({"ticket_table": {
        "t_show": 1, "t_firm": 6, "cells": 100, "no_data_share_before": 0.1, "no_data_share_after": 0.3,
        "firm_share_before": 0.09, "firm_share_after": 0.04, "zero_bus_cells": 12}}))
    n = render.extra_numbers(tmp_path)
    assert n["wp_ranked_cells"] == 7 and n["mask_t_firm"] == 6 and n["mask_cells"] == 100
    assert abs(n["mask_rough_after"] - 0.66) < 1e-9


def test_committed_outputs_fill_every_new_placeholder():
    """The committed findings.json and evidence_report.json carry every number the templates ask for."""
    from pathlib import Path
    repo = Path(__file__).resolve().parents[1]
    n = render.extra_numbers(repo / "data" / "processed")
    for key in ("wp_top_near", "wp_median_per_bus", "supply_share_low", "mask_no_data_after", "mask_firm_after"):
        assert key in n and n[key] is not None, key
