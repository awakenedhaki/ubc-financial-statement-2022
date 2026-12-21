"""Extract the remuneration table from the financial statement PDF.

Reads `REMUNERATIONS_PDF` (the remuneration pages of the FY22 Statement of
Financial Information) and writes `RAW_REMUNERATIONS`, one row per printed line.

Each page prints the table as two side-by-side columns, so every page is read as
two regions: a left and a right table. The first page starts lower because of the
report header, and the last page ends part way down. The regions and the pages
they apply to are configured in `config.toml`, measured in inches.

Requires Java, since tabula wraps the tabula-java library.
"""

import tomllib
import pandas as pd

from pathlib import Path
from typing import Dict, Any, List

from ubc_salaries.paths import CONFIG_FILE, RAW_REMUNERATIONS, REMUNERATIONS_PDF


def inch_to_point(inch: float) -> float:
    """Convert inches to PDF points (1 inch = 72 points)."""
    return inch * 72


def inches_to_points(inches: List[float]) -> List[float]:
    """Convert a list of lengths from inches to PDF points."""
    return [inch_to_point(inch) for inch in inches]


def build_table_measurement(
    measurement: Dict[str, Any], section: str, table: str
) -> List[float]:
    """Build the area of one table in the order tabula expects.

    The vertical bounds depend on the section (first page, middle pages, last
    page), while the horizontal bounds depend on the column (left or right).

    Args:
        measurement (Dict[str, Any]): The `table_measurements` config section.
        section (str): Section name, e.g. "first_page".
        table (str): Column of the page, "left" or "right".

    Returns:
        List[float]: Area as [top, left, bottom, right], in inches.
    """
    return [
        measurement[section]["top"],
        measurement["widths"][table]["left"],
        measurement[section]["bottom"],
        measurement["widths"][table]["right"],
    ]


def build_table_measurements(
    measurements: Dict[str, Any], section: str
) -> List[List[float]]:
    """Build the left and right table areas of a section, in points.

    Args:
        measurements (Dict[str, Any]): The `table_measurements` config section.
        section (str): Section name, e.g. "first_page".

    Returns:
        List[List[float]]: [left_area, right_area], each [top, left, bottom, right].
    """
    left_table = build_table_measurement(measurements, section, table="left")
    right_table = build_table_measurement(measurements, section, table="right")
    return [inches_to_points(left_table), inches_to_points(right_table)]


def extract_page_tables(
    pdf_path: Path, pages: str, table_measurements: List[List[float]]
) -> List[pd.DataFrame]:
    """Read every table area on the given pages of the PDF.

    Stream mode is used because the table has no ruling lines between cells.

    Args:
        pdf_path (Path): The PDF to read.
        pages (str): Page selection in tabula syntax, e.g. "2-121".
        table_measurements (List[List[float]]): Table areas in points.

    Returns:
        List[pd.DataFrame]: One table per area per page.
    """
    import tabula  # imported here so the other stages run without Java

    return tabula.read_pdf(
        pdf_path,
        pages=pages,
        encoding="utf-8",
        stream=True,
        multiple_tables=True,
        area=table_measurements,
    )


def load_config_file(config_file_path: Path) -> Dict[str, Any]:
    """Load a TOML configuration file."""
    with open(config_file_path, "rb") as f:
        return tomllib.load(f)


def run(
    pdf_path: Path = REMUNERATIONS_PDF,
    output: Path = RAW_REMUNERATIONS,
    config_file: Path = CONFIG_FILE,
) -> pd.DataFrame:
    """Extract the remuneration table from the PDF, section by section.

    Args:
        pdf_path (Path): The remuneration pages of the financial statement.
        output (Path): Where to write the raw table.
        config_file (Path): TOML file with page sections and table areas.

    Returns:
        pd.DataFrame: The raw, unprocessed remuneration table.
    """
    config = load_config_file(config_file)
    measurements = config["table_measurements"]

    raw_remunerations_table = pd.DataFrame()
    for section, parameters in config["sections"].items():
        table_measurements = build_table_measurements(measurements, section=section)
        parsed_tables = extract_page_tables(
            pdf_path,
            pages=parameters["page_numbers"],
            table_measurements=table_measurements,
        )
        raw_remunerations_table = pd.concat([raw_remunerations_table, *parsed_tables])

    output.parent.mkdir(parents=True, exist_ok=True)
    raw_remunerations_table.to_csv(output, index=False)
    return raw_remunerations_table
