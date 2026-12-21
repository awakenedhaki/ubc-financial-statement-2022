"""Parse the saved UBC professor directory into a table.

Reads `DIRECTORY_HTML`, a saved results page of the UBC directory search, and
writes `DIRECTORY` with directory_id, name, location, title, department and
raw_name.

The directory hides its text from scrapers: each cell starts with a
`printString("…",1)` script holding a copy of the text with every lowercase letter
shifted by one (e.g. "Ds Tps Abnpeu" for "Dr Tor Aamodt"), followed by the readable
text.
The regular expressions below skip the script and capture the readable text.

`raw_name` keeps the name exactly as listed, since it carries the clues needed to
tell surname from given names (commas, honorific position). `name` is a "First
Last" version for display only.
"""

import pandas as pd

from pathlib import Path

from ubc_salaries.identifiers import deterministic_ids
from ubc_salaries.paths import DIRECTORY, DIRECTORY_HTML


def clean_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Lowercase the column names."""
    df.columns = df.columns.str.lower()
    return df


def extract_substring(df: pd.DataFrame, column: str, pattern: str) -> pd.Series:
    """Extract the capture groups of `pattern` from a column."""
    return df[column].str.extract(pat=pattern)


def reorder_names(string: str) -> str:
    """Reorder "Last, First" into "First Last"."""
    surnames, given_names = string.split(",", 1)
    name = f"{given_names.strip()} {surnames.strip()}"
    return name


def extract_name_title_department(df: pd.DataFrame) -> pd.DataFrame:
    """Recover the readable name, title and department from the obfuscated cells.

    The "Title / Department" cell holds two `printString` scripts, one per value.
    The telephone and email column is dropped.

    Args:
        df (pd.DataFrame): Table as read from the HTML.

    Returns:
        pd.DataFrame: Table with 'name', 'location', 'title' and 'department'.
    """
    df["name"] = extract_substring(
        df, column="name", pattern=r"^printString\(.*\); \t(.*)$"
    )
    df[["title", "department"]] = extract_substring(
        df,
        column="title / department",
        pattern=r"^printString\(.*\); \t(.*) printString\(.*\); \t(.*)$",
    )
    return df.drop(columns=["telephone / email", "title / department"])


def process_names(df: pd.DataFrame) -> pd.DataFrame:
    """Keep the listed name as 'raw_name' and put 'name' in "First Last" order.

    Only names containing a comma are reordered. Other formats, such as
    "Adams Dr Robert L D", are left as listed and are handled by the parser in
    `ubc_salaries.names` during linkage.
    """
    df["raw_name"] = df["name"].str.strip()
    df.loc[df["name"].str.contains(","), "name"] = df[df["name"].str.contains(",")][
        "name"
    ].apply(reorder_names)

    df["name"] = df["name"].str.strip()
    return df


def run(input: Path = DIRECTORY_HTML, output: Path = DIRECTORY) -> pd.DataFrame:
    """Parse the professor directory HTML into a table with stable identifiers.

    Args:
        input (Path): Saved HTML of the UBC professor directory.
        output (Path): Where to write the processed table.

    Returns:
        pd.DataFrame: The processed directory table.
    """
    # The HTML has no charset declaration and would otherwise be read as Latin-1,
    # garbling accents ("AbellÃ³" instead of "Abelló")
    data = pd.read_html(input, encoding="utf-8")[0]

    cleaned_data = clean_column_names(data)
    cleaned_data = extract_name_title_department(data)
    cleaned_data = process_names(cleaned_data)
    cleaned_data.insert(
        0,
        "directory_id",
        deterministic_ids(cleaned_data, ["raw_name", "title", "department"]),
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    cleaned_data.to_csv(output, index=False)
    return cleaned_data
