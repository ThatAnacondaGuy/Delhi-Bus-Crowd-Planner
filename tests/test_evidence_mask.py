"""The evidence mask: no level where no bus ran or no ticket was seen; firm only from T_FIRM tickets."""
import numpy as np
import pandas as pd

from src.pipeline.config import T_FIRM, T_SHOW
from src.routing.evidence_mask import is_firm_ok, is_masked, mask_frame, mask_level_evidence


def test_thresholds_are_the_agreed_defaults():
    assert (T_SHOW, T_FIRM) == (1, 6)


def test_scalar_masks():
    assert is_masked(0, 2.0) is True            # no ticket
    assert is_masked(5, 0) is True              # no bus ran: riders / 0 buses is not a crowd
    assert is_masked(5, float("nan")) is True   # unknown buses
    assert is_masked(1, 0.3) is False           # one ticket is shown (but rough)
    assert is_firm_ok(T_FIRM - 1) is False and is_firm_ok(T_FIRM) is True


def test_level_and_evidence_scalar():
    assert mask_level_evidence("crowded", "many_tickets", 40, 0) == ("no_data", "none")
    assert mask_level_evidence("seats", "rough", 0, 3.0) == ("no_data", "none")
    assert mask_level_evidence("standing", "many_tickets", T_FIRM - 1, 2.0) == ("standing", "rough")
    assert mask_level_evidence("standing", "many_tickets", T_FIRM, 2.0) == ("standing", "many_tickets")
    assert mask_level_evidence("crowded", "rough", 2, 2.0) == ("crowded", "rough")


def test_frame_mask_leaves_no_level_for_masked_cells_and_no_firm_under_t_firm():
    rng = np.random.default_rng(1)
    n = 500
    df = pd.DataFrame({"tickets": rng.integers(0, 12, n), "buses": rng.choice([0.0, 0.5, 2.0, np.nan], n),
                       "level": rng.choice(["seats", "standing", "crowded"], n),
                       "evidence": rng.choice(["many_tickets", "rough"], n),
                       "people_low": 1.0, "people_mid": 2.0, "people_high": 3.0})
    out = mask_frame(df)
    m = (df.tickets < T_SHOW) | df.buses.isna() | (df.buses <= 0)
    assert (out.loc[m, "level"] == "no_data").all() and (out.loc[m, "evidence"] == "none").all()
    assert out.loc[m, ["people_low", "people_mid", "people_high"]].isna().all().all()
    assert (out.loc[~m, "level"] == df.loc[~m, "level"]).all()
    assert not ((out.evidence == "many_tickets") & (out.tickets < T_FIRM)).any()
    assert (df.level != "no_data").all()        # the input was untouched


def test_evidence_report_table_buckets_and_shares(tmp_path):
    from scripts.evidence_report import bucket, ticket_table
    assert list(bucket(pd.Series([0, 1, 2, 3, 5, 6, 19, 20, 300]))) == ["0", "1-2", "1-2", "3-5", "3-5", "6-19", "6-19", "20+", "20+"]
    df = pd.DataFrame({"level": ["seats", "crowded", "crowded", "standing"], "evidence": ["rough", "many_tickets", "many_tickets", "many_tickets"],
                       "tickets": [0, 9, 9, 3], "buses": [1.0, 0.0, 2.0, 2.0],
                       "people_low": 1.0, "people_mid": 2.0, "people_high": 3.0})
    df.to_parquet(tmp_path / "stretch_crowding.parquet")
    t = ticket_table(tmp_path)
    assert t["cells"] == 4 and t["no_data_share_before"] == 0.0 and t["no_data_share_after"] == 0.5
    assert t["zero_bus_cells"] == 1 and t["firm_share_after"] == 0.25
