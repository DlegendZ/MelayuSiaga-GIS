import pytest

from scripts.terrain_context import summarize
from scripts.weight_sensitivity import orders_by_weight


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


def test_weight_sweep_reports_where_terrain_overtakes_records():
    bands = orders_by_weight({1: 1.0, 2: 0.0}, {1: 0.0, 2: 1.0}, steps=10)
    assert bands == [(0.0, (1, 2)), (0.6, (2, 1))]
