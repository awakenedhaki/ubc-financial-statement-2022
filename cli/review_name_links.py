# Loading Packages
import click
import pandas as pd

from pathlib import Path

# Constants
REVIEW_QUEUE = Path.cwd() / "data" / "tmp" / "review_queue.csv"
DECISIONS = Path.cwd() / "data" / "manual" / "link_decisions.csv"
DECISION_COLUMNS = [
    "remuneration_id",
    "directory_id",
    "decision",
    "rem_name",
    "dir_name",
    "note",
]
VALID_DECISIONS = {"match", "no_match", "unsure"}


# Helper Functions
def load_decisions():
    """
    Load the manual decisions recorded so far.

    Returns:
        pd.DataFrame: Decisions, empty if none have been recorded.
    """
    if not DECISIONS.exists():
        return pd.DataFrame(columns=DECISION_COLUMNS)
    return pd.read_csv(DECISIONS, dtype=str).fillna("")


def append_decisions(rows):
    """
    Append decisions to the decisions file, keeping the latest per pair.

    Args:
        rows (list[dict]): Decisions with the keys in DECISION_COLUMNS.
    """
    decisions = pd.concat(
        [load_decisions(), pd.DataFrame(rows, columns=DECISION_COLUMNS)],
        ignore_index=True,
    )
    decisions = decisions.drop_duplicates(
        ["remuneration_id", "directory_id"], keep="last"
    )
    DECISIONS.parent.mkdir(parents=True, exist_ok=True)
    decisions.to_csv(DECISIONS, index=False)


def display_candidates(candidates):
    """
    Display enumerated directory candidates for one remuneration row.

    Args:
        candidates (pd.DataFrame): Review queue rows for one remuneration id.
    """
    for i, row in enumerate(candidates.itertuples()):
        click.echo(
            message=f"{i}: {row.dir_name} | {row.title} | {row.department} "
            f"({row.score:.2f} {row.tier})"
        )


def review_interactively(queue):
    """
    Prompt for a decision on each remuneration row in the review queue.

    The user picks the index of the matching directory entry, -1 for no match,
    -2 if unsure, or -3 to stop. Each decision is saved immediately, so the
    review can be resumed after rerunning scripts/process/link_names.py.

    Args:
        queue (pd.DataFrame): Review queue.
    """
    decided = set(load_decisions()["remuneration_id"])
    pending = queue[~queue["remuneration_id"].isin(decided)]
    groups = list(pending.groupby("remuneration_id", sort=False))

    for n, (remuneration_id, candidates) in enumerate(groups, start=1):
        first = candidates.iloc[0]
        click.echo(
            message=click.style(f"[{n}/{len(groups)}] ", fg="blue")
            + click.style(f"{first.rem_name} (${first.remuneration:,})", fg="green")
        )
        display_candidates(candidates)
        index = click.prompt(
            "Which entry matches? (-1 none, -2 unsure, -3 quit)",
            type=click.IntRange(-3, len(candidates) - 1),
        )
        if index == -3:
            break
        if index < 0:
            decision = "no_match" if index == -1 else "unsure"
            rows = [
                {
                    "remuneration_id": remuneration_id,
                    "directory_id": "",
                    "decision": decision,
                    "rem_name": first.rem_name,
                }
            ]
        else:
            chosen = candidates.iloc[index]
            rows = [
                {
                    "remuneration_id": remuneration_id,
                    "directory_id": chosen.directory_id,
                    "decision": "match",
                    "rem_name": first.rem_name,
                    "dir_name": chosen.dir_name,
                }
            ]
        append_decisions(rows)
        click.clear()


def ingest_sheet(path):
    """
    Record the decisions filled into the 'decision' column of a review sheet.

    Args:
        path (Path): Review queue CSV edited in a spreadsheet.
    """
    sheet = pd.read_csv(path, dtype=str).fillna("")
    sheet["decision"] = sheet["decision"].str.strip().str.lower()
    filled = sheet[sheet["decision"] != ""]
    invalid = filled[~filled["decision"].isin(VALID_DECISIONS)]
    if not invalid.empty:
        raise click.BadParameter(
            f"Unknown decisions {sorted(invalid['decision'].unique())}; "
            f"use one of {sorted(VALID_DECISIONS)}"
        )
    append_decisions(filled[DECISION_COLUMNS].to_dict("records"))
    click.echo(message=f"Recorded {len(filled)} decisions in {DECISIONS}")


# Main Function
@click.command()
@click.option(
    "--from-sheet",
    type=click.Path(exists=True, path_type=Path),
    help="Ingest decisions typed into the 'decision' column of a review queue CSV.",
)
def main(from_sheet):
    if from_sheet:
        ingest_sheet(from_sheet)
        return
    click.clear()
    review_interactively(pd.read_csv(REVIEW_QUEUE))


if __name__ == "__main__":
    main()
