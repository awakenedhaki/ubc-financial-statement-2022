"""Identifiers that stay the same every time the pipeline runs.

Manual linkage decisions are keyed on these ids, so random ids (uuid4) would
orphan every decision on the next run.
"""

import pandas as pd

from typing import List
from uuid import UUID, uuid5

# Arbitrary fixed namespace; changing it changes every id
NAMESPACE = UUID("3f0b7c1e-6d2a-4c55-9a7e-2b8f1d4e6a90")


def deterministic_ids(df: pd.DataFrame, columns: List[str]) -> pd.Series:
    """Build UUIDs that are stable across runs from the values of the given columns.

    Rows with identical values are told apart by their order of occurrence, so
    the identifiers only change if the underlying records change.

    Args:
        df (pd.DataFrame): Input DataFrame.
        columns (List[str]): Columns whose values identify a record.

    Returns:
        pd.Series: UUID strings aligned with the DataFrame index.
    """
    keys = df[columns].fillna("").astype(str).agg("|".join, axis=1)
    occurrence = keys.groupby(keys).cumcount().astype(str)
    return (keys + "|" + occurrence).map(lambda key: str(uuid5(NAMESPACE, key)))
