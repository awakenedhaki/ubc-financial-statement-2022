"""Record manual decisions on the linkage review queue.

Decisions are appended to `LINK_DECISIONS`, one row per decision:

- "match": the remuneration row is this directory entry.
- "no_match": this directory entry is not the person. With a blank directory_id
  it means none of the candidates are.
- "unsure": with a blank directory_id, set the person aside without linking.

The decisions file is tracked in git and is the source of truth: it overrides
automatic links, and people with a decision leave the queue on the next
`make link`. Decisions are keyed on the stable ids, so they survive re-runs.
"""

import click
import pandas as pd

from pathlib import Path

from ubc_salaries.linkage import DECISION_COLUMNS, load_decisions
from ubc_salaries.paths import LINK_DECISIONS, REVIEW_QUEUE

VALID_DECISIONS = {"match", "no_match", "unsure"}


def append_decisions(rows):
    """Append decisions to the decisions file, keeping the latest per pair.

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
    LINK_DECISIONS.parent.mkdir(parents=True, exist_ok=True)
    decisions.to_csv(LINK_DECISIONS, index=False)


def display_candidates(candidates):
    """Print the numbered candidates of one remuneration row."""
    for i, row in enumerate(candidates.itertuples()):
        click.echo(
            message=f"{i}: {row.dir_name} | {row.title} | {row.department} "
            f"({row.score:.2f} {row.tier})"
        )


def review_interactively(queue):
    """Prompt for a decision on each remuneration row in the review queue.

    The user picks the index of the matching directory entry, -1 for no match,
    -2 if unsure, or -3 to stop. Each decision is saved immediately, so the
    review can be resumed after rerunning `make link`.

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
    """Record the decisions typed into the 'decision' column of a review sheet.

    Rows with a blank decision are ignored, so a partly filled sheet can be
    ingested and finished later.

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
    click.echo(message=f"Recorded {len(filled)} decisions in {LINK_DECISIONS}")


def run(from_sheet=None, review_queue=REVIEW_QUEUE):
    """Review the queue interactively, or ingest decisions from an edited sheet.

    Args:
        from_sheet (Path | None): Review queue CSV with a filled 'decision' column.
        review_queue (Path): Review queue written by the linkage step.
    """
    if from_sheet:
        ingest_sheet(from_sheet)
        return
    click.clear()
    review_interactively(pd.read_csv(review_queue))
