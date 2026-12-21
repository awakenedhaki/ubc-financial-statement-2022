"""Clean the raw remuneration table extracted from the PDF.

Reads `RAW_REMUNERATIONS` and writes `REMUNERATIONS` with one row per employee:
id, name, given_name, surname, remuneration and expenses.

The extraction yields one row per printed line, so two artifacts of the PDF
layout have to be undone:

- Names too long for their cell wrap onto the next line. The continuation comes
  out as an "orphan" row that has a name fragment but no remuneration or
  expenses, and it is joined back onto the employee above it.
- Employees without expenses are printed with "-", which becomes missing.

Names are printed as "Surname, Given Names" and are split on the first ", ".
"""

import numpy as np
import pandas as pd

from pathlib import Path

from ubc_salaries.identifiers import deterministic_ids
from ubc_salaries.paths import RAW_REMUNERATIONS, REMUNERATIONS


def clean_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Drop non-word characters from the column names and casefold them.

    The PDF headers "Name", "Remuneration" and "Expenses*" become "name",
    "remuneration" and "expenses".
    """
    df.columns = df.columns.str.replace(pat=r"\W", repl="", regex=True).str.casefold()
    return df


def build_employee_name(parent: str, orphan: str) -> str:
    """Join a wrapped name fragment onto the name it was split from.

    A fragment following a trailing hyphen is the rest of a hyphenated name
    ("Abdul-" + "Mageed"), so it is joined without a space.
    """
    if parent.endswith("-"):
        combined_name = f"{parent}{orphan}"
    else:
        combined_name = f"{parent} {orphan}"
    return combined_name


def search_empty_rows(df: pd.DataFrame) -> np.ndarray:
    """Flag the rows in which every value is missing."""
    return df.isnull().values.all(axis=1)


def match_orphaned_names(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Join wrapped name fragments onto the employee they belong to.

    An orphan is a row with a value in `column` but nothing else. It belongs to
    the closest row above it that is not itself an orphan, so a name wrapped over
    several lines is rebuilt from consecutive orphans in order.

    Args:
        df (pd.DataFrame): Table with a default RangeIndex.
        column (str): Name column.

    Returns:
        pd.DataFrame: The table without orphan rows, names completed.
    """
    adopted_names_df = df.copy()
    is_orphaned_names = search_empty_rows(df.drop(columns=column))
    adopted_names_df = adopted_names_df[~is_orphaned_names]

    orphan_location = np.flatnonzero(is_orphaned_names)
    previous_location = -1
    offset = 1
    for location in orphan_location:
        # Consecutive orphans share the parent found for the first one
        if previous_location == (location - 1):
            offset += 1
        else:
            offset = 1

        parent_name = adopted_names_df.loc[location - offset, column]
        orphan_name = df.loc[location, column]
        employee_name = build_employee_name(parent_name, orphan_name)

        adopted_names_df.at[location - offset, column] = employee_name
        previous_location = location

    return adopted_names_df


def na_if(df: pd.DataFrame, column: str, value) -> pd.DataFrame:
    """Replace `value` with NaN in one column."""
    df[column] = df[column].replace(to_replace=value, value=np.nan)
    return df


def split_column(df: pd.DataFrame, column: str, delim: str) -> pd.DataFrame:
    """Split a column into two at the first occurrence of `delim`."""
    return df[column].str.split(pat=delim, n=1, expand=True)


def process_table(table: pd.DataFrame) -> pd.DataFrame:
    """Turn the line-by-line extraction into one row per employee.

    Normalizes the column names, drops blank lines, rebuilds wrapped names,
    converts the amounts to numbers and splits names into surname and given name.

    Args:
        table (pd.DataFrame): Raw table from the extraction step.

    Returns:
        pd.DataFrame: Processed table with a fresh RangeIndex.
    """
    cleaned_df = clean_column_names(table)
    non_empty_rows_df = cleaned_df.dropna(how="all").reset_index(drop=True)
    matched_names_df = match_orphaned_names(non_empty_rows_df, column="name")

    # "-" in the expenses column means the employee claimed no expenses
    na_replace_df = na_if(matched_names_df, column="expenses", value="-")

    # Amounts are printed with thousands separators, e.g. "221,891"
    numeric_columns = ["remuneration", "expenses"]
    na_replace_df[numeric_columns] = na_replace_df[numeric_columns].replace(
        ",", "", regex=True
    )

    type_casted_df = na_replace_df.astype(
        dtype={"remuneration": "int32", "expenses": "int32"},
        # expenses has NaN, which int32 can't hold, so it silently stays text
        errors="ignore",
    )

    name_columns = ["surname", "given_name"]
    type_casted_df[name_columns] = split_column(
        type_casted_df, column="name", delim=", "
    )

    return type_casted_df.reset_index(drop="index")


def run(input: Path = RAW_REMUNERATIONS, output: Path = REMUNERATIONS) -> pd.DataFrame:
    """Process the raw remuneration table and assign stable identifiers.

    Args:
        input (Path): Raw table written by the extraction step.
        output (Path): Where to write the processed table.

    Returns:
        pd.DataFrame: The processed remuneration table.
    """
    raw_remunerations_table = pd.read_csv(input)
    processed_remunerations_table = process_table(raw_remunerations_table)

    processed_remunerations_table["id"] = deterministic_ids(
        processed_remunerations_table, ["name", "remuneration", "expenses"]
    )

    column_order = ["id", "name", "given_name", "surname", "remuneration", "expenses"]
    processed_remunerations_table = processed_remunerations_table[column_order]

    output.parent.mkdir(parents=True, exist_ok=True)
    processed_remunerations_table.to_csv(output, index=False)
    return processed_remunerations_table
