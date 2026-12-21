"""Stable identifiers, which manual linkage decisions depend on."""

import pandas as pd

from ubc_salaries.identifiers import deterministic_ids


def test_ids_are_stable_and_distinguish_duplicates():
    df = pd.DataFrame(
        {
            "name": ["Wong, Vincent", "Wong, Vincent", "Reid, Andrea"],
            "expenses": [None, None, "10"],
        }
    )
    first = deterministic_ids(df, ["name", "expenses"])
    second = deterministic_ids(df.copy(), ["name", "expenses"])

    assert first.tolist() == second.tolist()
    assert first.is_unique
