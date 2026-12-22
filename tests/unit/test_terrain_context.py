import pytest

from scripts.terrain_context import summarize
from scripts.weight_sensitivity import sweep


def test_summary_reports_median_height_and_low_share_per_rw():
    cells = {
        2: [(9.0, 6.0), (10.0, 7.0), (11.0, 8.0)],
        1: [(4.0, 1.0), (5.0, 2.0), (6.0, 3.0), (7.0, 4.0)],
    }
    rows = summarize(cells, low_band_m=3.0, classes={1: "HIGH"}, distances={1: 12.4})
    assert [row["rw_no"] for row in rows] == [1, 2]
    low, high = rows
    assert (low["elev_median_m"], low["hand_median_m"], low["share_low"]) == (5.5, 2.5, 0.75)
    assert (low["priority_class"], low["dist_river_m"]) == ("HIGH", 12)
    assert (high["hand_median_m"], high["share_low"], high["dist_river_m"]) == (7.0, 0.0, None)


def test_rw_without_dem_cells_stops():
    with pytest.raises(ValueError, match="no DEM cell"):
        summarize({1: []}, low_band_m=3.0)


def test_sweep_compares_every_setting_with_the_default_order():
    units = {
        ("A", 1): {"H": 1.0, "F": 0.0, "low": 0.0, "bank": 0.0},
        ("A", 2): {"H": 0.0, "F": 1.0, "low": 1.0, "bank": 1.0},
    }
    results = list(sweep(units, step=0.5, min_record_weight=0.0, top=1))
    default = [r for r in results if r[:3] == (0.0, 0.0, 0.0)][0]
    flipped = [r for r in results if r[:3] == (0.5, 0.5, 0.0)][0]
    assert (default[3], default[4]) == (1.0, 1)
    assert (flipped[3], flipped[4]) == (-1.0, 0)
