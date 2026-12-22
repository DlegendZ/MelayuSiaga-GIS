import pytest

from km_flood_priority.core.corridor import rank_corridor


def row(kelurahan, rw_no, score, episodes=0, depth=None):
    return {
        "kelurahan": kelurahan,
        "rw_no": rw_no,
        "final_score": score,
        "n_episodes": episodes,
        "max_depth_cm": depth,
    }


def test_rank_orders_by_score_then_episodes_depth_and_name():
    rows = [
        row("B", 1, 0.4),
        row("A", 2, 0.4, episodes=1),
        row("C", 1, 0.9),
        row("A", 1, 0.4),
        row("D", 1, 0.4, episodes=1, depth=50),
    ]

    ranked = rank_corridor(rows)

    assert [(r["kelurahan"], r["rw_no"], r["corridor_rank"]) for r in ranked] == [
        ("C", 1, 1),
        ("D", 1, 2),
        ("A", 2, 3),
        ("A", 1, 4),
        ("B", 1, 5),
    ]
    assert "corridor_rank" not in rows[0]


def test_rank_treats_missing_values_as_zero():
    ranked = rank_corridor([row("A", 1, None), row("A", 2, 0.1)])
    assert [r["rw_no"] for r in ranked] == [2, 1]


def test_rank_refuses_the_same_rw_twice():
    with pytest.raises(ValueError, match="RW 3 of A appears in more than one input"):
        rank_corridor([row("A", 3, 0.5), row("A", 3, 0.5)])
