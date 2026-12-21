"""Command-line entry point to the pipeline, run as `python -m ubc_salaries.cli`.

The Makefile targets wrap these commands (see "Usage" in the README).
"""

import click

from pathlib import Path

from ubc_salaries.paths import ROOT


def relative(path: Path) -> Path:
    """Show paths relative to the project root in messages."""
    return path.relative_to(ROOT)


@click.group()
def main():
    r"""Link UBC remunerations to the professor directory.

    \b
    Run the commands in this order:
      extract  PDF -> raw table (only needed once; requires Java)
      process  clean the remuneration table and the directory
      link     match names and write the review queue
      review   decide the queued matches, then run `link` again
    """


@main.command()
def extract():
    """Extract the raw remuneration table from the financial statement PDF."""
    from ubc_salaries.remunerations import extract

    table = extract.run()
    click.echo(
        message=f"Extracted {len(table)} rows -> {relative(extract.RAW_REMUNERATIONS)}"
    )


@main.command()
def process():
    """Process the remuneration table and the professor directory."""
    from ubc_salaries import directory
    from ubc_salaries.remunerations import process as remunerations

    table = remunerations.run()
    click.echo(
        message=f"Remunerations: {len(table)} rows"
        f" -> {relative(remunerations.REMUNERATIONS)}"
    )
    table = directory.run()
    click.echo(
        message=f"Directory:     {len(table)} rows -> {relative(directory.DIRECTORY)}"
    )


@main.command()
def link():
    """Link remunerations to directory entries and refresh the review queue."""
    from ubc_salaries import linkage

    s = linkage.run()
    lines = [
        f"Remuneration rows:              {s['remuneration_rows']:>6}",
        f"  with >=1 candidate:           {s['with_candidate']:>6}",
        f"  auto-accepted:                {s['auto_accepted']:>6}",
        f"  resolved by manual decisions: {s['resolved_manually']:>6}",
        f"  in review queue:              {s['queued_people']:>6}"
        f" ({s['queued_pairs']} pairs)",
        f"Directory rows:                 {s['directory_rows']:>6}",
        f"  with no candidate:            {s['directory_unmatched']:>6}",
        f"Linked pairs written:           {s['linked']:>6} -> {relative(s['output'])}",
        f"  by method: {s['by_method']}",
    ]
    click.echo(message="\n".join(lines))
    if s["shared_directory_rows"]:
        click.echo(
            message=click.style(
                f"  WARNING: {s['shared_directory_rows']} linked rows"
                " share a directory entry",
                fg="yellow",
            )
        )


@main.command()
@click.option(
    "--from-sheet",
    type=click.Path(exists=True, path_type=Path),
    help="Ingest decisions typed into the 'decision' column of a review queue CSV.",
)
def review(from_sheet):
    """Decide queued matches: pick a number, -1 none, -2 unsure, -3 quit."""
    from ubc_salaries import review as review_queue

    review_queue.run(from_sheet)


if __name__ == "__main__":
    main()
