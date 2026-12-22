"""Rank RW from several kelurahan results as one corridor."""


def corridor_key(row):
    """Order by final score, then episodes and depth, then name: highest priority first."""
    return (
        -(row.get("final_score") or 0),
        -(row.get("n_episodes") or 0),
        -(row.get("max_depth_cm") or 0),
        row.get("kelurahan") or "",
        row.get("rw_no") or 0,
    )


def rank_corridor(rows):
    """Return copies of the rows in corridor order with a 1-based corridor_rank.

    Raises ValueError when an RW appears twice, which means one kelurahan was merged twice.
    """
    seen = set()
    for row in rows:
        key = (row.get("kelurahan"), row.get("rw_no"))
        if key in seen:
            raise ValueError(f"RW {key[1]} of {key[0]} appears in more than one input")
        seen.add(key)
    ordered = sorted(rows, key=corridor_key)
    return [{**row, "corridor_rank": rank} for rank, row in enumerate(ordered, start=1)]
