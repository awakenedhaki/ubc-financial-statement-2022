"""Link remuneration rows to professor directory entries by name.

Reads `REMUNERATIONS`, `DIRECTORY`, `NICKNAMES` and the manual `LINK_DECISIONS`,
and writes:

- `LINK_CANDIDATES`: every candidate pair with its scores, for inspection.
- `REVIEW_QUEUE`: the pairs that still need a human decision.
- `PROFESSOR_REMUNERATIONS`: the accepted links, joined to both tables.

The linkage runs in five steps:

1. Blocking: only pairs whose surnames are equal, nested ("abanto salguero" and
   "salguero") or nearly equal are compared.
2. Scoring: surname and given-name similarities are combined into one score,
   using every reading of an ambiguous directory name and keeping the best.
3. Tiers: "exact" (same surname and first name), "strong" (same surname and a
   nickname, prefix or initial match) or "weak" (anything else worth a look).
4. Auto-accept: an exact or strong pair is accepted only if it beats every
   competing candidate of either person by AUTO_ACCEPT_MARGIN and neither name
   occurs twice in its own table (e.g. two "Vincent Wong" on the payroll).
5. Decisions: manual decisions override automatic links, and people with a
   decision leave the review queue.
"""

import pandas as pd

from collections import defaultdict
from pathlib import Path
from typing import Dict, Set, Tuple

from rapidfuzz.distance import JaroWinkler
from rapidfuzz.process import cdist

from ubc_salaries.names import ParsedName, parse_directory_name, parse_remuneration_name
from ubc_salaries.paths import (
    DIRECTORY,
    LINK_CANDIDATES,
    LINK_DECISIONS,
    NICKNAMES,
    PROFESSOR_REMUNERATIONS,
    REMUNERATIONS,
    REVIEW_QUEUE,
)

# Thresholds were tuned by reading samples of each tier of the FY22 data.

# Blocking: surnames at least this similar (Jaro-Winkler) are compared
SURNAME_BLOCK_THRESHOLD = 0.92

# Scoring: score = SURNAME_WEIGHT * surname_sim + (1 - SURNAME_WEIGHT) * given_sim
SURNAME_WEIGHT = 0.55
# Subtracted when first names line up but middle initials differ ("James Z" vs
# "James C-H"), enough to drop a pair out of the strong tier
MIDDLE_INITIAL_PENALTY = 0.15
# Fuzzy (Jaro-Winkler only) similarities are capped below the "strong" tier so
# that near-misses like Marin/Martin or Johan/John always go to review
FUZZY_CAP = 0.85

# Tiers
STRONG_SURNAME = 0.95
STRONG_GIVEN = 0.9
CANDIDATE_THRESHOLD = 0.80
# Below this, a "weak" candidate only shares a surname (e.g. Daniel vs Denise Pugh)
MIN_WEAK_GIVEN = 0.75

# Candidates kept per remuneration row, best first
MAX_CANDIDATES = 5
# Lead over the best competing candidate needed to auto-accept
AUTO_ACCEPT_MARGIN = 0.10

DECISION_COLUMNS = [
    "remuneration_id",
    "directory_id",
    "decision",
    "rem_name",
    "dir_name",
    "note",
]


def load_nicknames(path: Path = NICKNAMES) -> Dict[str, Set[str]]:
    """Load a symmetric lookup of name/nickname equivalences.

    Args:
        path (Path): CSV with 'name' and 'nickname' columns.

    Returns:
        Dict[str, Set[str]]: Each name mapped to its equivalent names.
    """
    lookup = defaultdict(set)
    for name, nickname in pd.read_csv(path).itertuples(index=False):
        lookup[name].add(nickname)
        lookup[nickname].add(name)
    return lookup


def block_surnames(rem_keys: Set[str], dir_keys: Set[str]) -> Dict[str, Set[str]]:
    """Find which directory surnames are worth comparing to each remuneration surname.

    A pair is kept when the surnames are identical, when the tokens of one are a
    subset of the other (e.g. "abanto salguero" and "salguero"), or when their
    Jaro-Winkler similarity reaches SURNAME_BLOCK_THRESHOLD.

    Args:
        rem_keys (Set[str]): Space-joined remuneration surname tokens.
        dir_keys (Set[str]): Space-joined directory surname tokens.

    Returns:
        Dict[str, Set[str]]: Each remuneration surname mapped to the directory
        surnames it should be compared with.
    """
    blocks = defaultdict(set)

    by_token = defaultdict(set)
    for dir_key in dir_keys:
        for token in dir_key.split():
            by_token[token].add(dir_key)
    for rem_key in rem_keys:
        rem_tokens = set(rem_key.split())
        for token in rem_tokens:
            for dir_key in by_token.get(token, ()):
                dir_tokens = set(dir_key.split())
                if rem_tokens <= dir_tokens or dir_tokens <= rem_tokens:
                    blocks[rem_key].add(dir_key)

    rem_list, dir_list = sorted(rem_keys), sorted(dir_keys)
    scores = cdist(
        [k.replace(" ", "") for k in rem_list],
        [k.replace(" ", "") for k in dir_list],
        scorer=JaroWinkler.normalized_similarity,
        score_cutoff=SURNAME_BLOCK_THRESHOLD,
        workers=-1,
    )
    for i, j in zip(*scores.nonzero()):
        blocks[rem_list[i]].add(dir_list[j])
    return blocks


def token_similarity(a: str, b: str, nicknames: Dict[str, Set[str]]) -> float:
    """Compare two given-name tokens, allowing for initials, nicknames and prefixes.

    Args:
        a (str): First token.
        b (str): Second token.
        nicknames (Dict[str, Set[str]]): Name/nickname equivalences.

    Returns:
        float: Similarity between 0 and 1.
    """
    if len(a) == 1 or len(b) == 1:
        return 0.75 if a[0] == b[0] else 0.0
    if a == b:
        return 1.0
    if b in nicknames.get(a, ()):
        return 0.9
    if len(a) >= 3 and len(b) >= 3 and (a.startswith(b) or b.startswith(a)):
        return 0.9
    return min(JaroWinkler.normalized_similarity(a, b), FUZZY_CAP)


def given_similarity(
    rem: ParsedName, dir: ParsedName, nicknames: Dict[str, Set[str]]
) -> float:
    """Score how well the given names agree, using the best pair of tokens.

    The directory's parenthesized nicknames count as first names. Matches that
    don't pair the first token on both sides are discounted, since "Anderson, L.
    Mark" matching "Mark Anderson" is weaker evidence than first-to-first.

    Args:
        rem (ParsedName): Remuneration name.
        dir (ParsedName): Directory reading.
        nicknames (Dict[str, Set[str]]): Name/nickname equivalences.

    Returns:
        float: Similarity between 0 and 1, or 0.5 (neutral) when either side
        has no given name.
    """
    if not rem.given or not dir.given:
        return 0.5
    dir_tokens = list(enumerate(dir.given)) + [(0, n) for n in dir.nicknames]
    best, first_to_first = 0.0, False
    for i, a in enumerate(rem.given):
        for j, b in dir_tokens:
            similarity = token_similarity(a, b, nicknames)
            if i or j:  # not first name to first name
                similarity *= 0.95
            if similarity > best:
                best, first_to_first = similarity, not (i or j)

    # Only penalize differing middle initials when the first names are aligned,
    # otherwise "Chinten James" vs "James Chinten" would count as a conflict
    middle_conflict = (
        first_to_first
        and len(rem.given) > 1
        and len(dir.given) > 1
        and rem.given[1][0] != dir.given[1][0]
    )
    return best - MIDDLE_INITIAL_PENALTY * middle_conflict


def surname_similarity(rem: ParsedName, dir: ParsedName) -> float:
    """Score surnames: 1 if equal, 0.95 if one contains the other, else fuzzy."""
    if rem.surname_key == dir.surname_key:
        return 1.0
    if set(rem.surname) <= set(dir.surname) or set(dir.surname) <= set(rem.surname):
        return 0.95
    return min(
        JaroWinkler.normalized_similarity(rem.surname_key, dir.surname_key), FUZZY_CAP
    )


def classify(surname_sim: float, given_sim: float, score: float) -> str:
    """Assign the tier of a pair, or "" when it isn't worth keeping."""
    if surname_sim == 1.0 and given_sim == 1.0:
        return "exact"
    if surname_sim >= STRONG_SURNAME and given_sim >= STRONG_GIVEN:
        return "strong"
    if score >= CANDIDATE_THRESHOLD and given_sim >= MIN_WEAK_GIVEN:
        return "weak"
    return ""


def full_name_key(parsed: ParsedName) -> str:
    """Key used to detect people sharing the same name within one table."""
    return f"{parsed.surname_key}|{' '.join(parsed.given)}"


def generate_candidates(
    remunerations: pd.DataFrame, directory: pd.DataFrame, nicknames: Dict[str, Set[str]]
) -> pd.DataFrame:
    """Score every blocked remuneration/directory pair and keep the top candidates.

    Besides the scores, each pair gets the columns used by the auto-accept rule:
    candidate counts on both sides, how many people share each name, and the
    margin over the best competing candidate.

    Args:
        remunerations (pd.DataFrame): Processed remuneration table.
        directory (pd.DataFrame): Processed directory table with 'raw_name'.
        nicknames (Dict[str, Set[str]]): Name/nickname equivalences.

    Returns:
        pd.DataFrame: One row per candidate pair, ranked within each remuneration row.
    """
    rem_parsed = {
        row.id: parse_remuneration_name(row.surname, row.given_name)
        for row in remunerations.itertuples()
    }
    dir_readings = {
        row.directory_id: parse_directory_name(row.raw_name)
        for row in directory.itertuples()
    }

    readings_by_surname = defaultdict(list)
    for directory_id, readings in dir_readings.items():
        for reading in readings:
            readings_by_surname[" ".join(reading.surname)].append(
                (directory_id, reading)
            )

    blocks = block_surnames(
        {" ".join(p.surname) for p in rem_parsed.values()}, set(readings_by_surname)
    )

    rows = []
    for remuneration_id, rem in rem_parsed.items():
        best: Dict[str, Tuple] = {}
        for dir_surname in blocks.get(" ".join(rem.surname), ()):
            for directory_id, reading in readings_by_surname[dir_surname]:
                surname_sim = surname_similarity(rem, reading)
                given_sim = given_similarity(rem, reading, nicknames)
                score = SURNAME_WEIGHT * surname_sim + (1 - SURNAME_WEIGHT) * given_sim
                tier = classify(surname_sim, given_sim, score)
                if tier and score > best.get(directory_id, (0,))[0]:
                    best[directory_id] = (score, surname_sim, given_sim, tier)
        for directory_id, (score, surname_sim, given_sim, tier) in best.items():
            rows.append(
                (remuneration_id, directory_id, score, surname_sim, given_sim, tier)
            )

    candidates = pd.DataFrame(
        rows,
        columns=[
            "remuneration_id",
            "directory_id",
            "score",
            "surname_sim",
            "given_sim",
            "tier",
        ],
    )
    candidates = candidates.sort_values(
        ["remuneration_id", "score"], ascending=[True, False]
    )
    candidates["rank"] = candidates.groupby("remuneration_id").cumcount() + 1
    candidates = candidates[candidates["rank"] <= MAX_CANDIDATES].copy()

    candidates["n_candidates"] = candidates.groupby("remuneration_id")[
        "directory_id"
    ].transform("size")
    candidates["n_dir_candidates"] = candidates.groupby("directory_id")[
        "remuneration_id"
    ].transform("size")

    rem_keys = pd.Series({k: full_name_key(p) for k, p in rem_parsed.items()})
    dir_keys = pd.Series({k: full_name_key(r[0]) for k, r in dir_readings.items() if r})
    candidates["rem_name_dupes"] = candidates["remuneration_id"].map(
        rem_keys.map(rem_keys.value_counts())
    )
    candidates["dir_name_dupes"] = (
        candidates["directory_id"]
        .map(dir_keys.map(dir_keys.value_counts()))
        .fillna(1)
        .astype(int)
    )

    # Margin over the best competing candidate on either side of the pair
    def runner_up(group: str) -> pd.Series:
        second = candidates.groupby(group)["score"].transform(
            lambda scores: scores.nlargest(2).iloc[-1] if len(scores) > 1 else 0.0
        )
        top = candidates.groupby(group)["score"].transform("max")
        return second.where(candidates["score"] == top, top)

    candidates["margin"] = candidates["score"] - pd.concat(
        [runner_up("remuneration_id"), runner_up("directory_id")], axis=1
    ).max(axis=1)

    candidates["auto_accept"] = (
        candidates["tier"].isin(["exact", "strong"])
        & (candidates["margin"] >= AUTO_ACCEPT_MARGIN)
        & (candidates["rem_name_dupes"] == 1)
        & (candidates["dir_name_dupes"] == 1)
    )
    return candidates.round({"score": 3, "surname_sim": 3, "given_sim": 3, "margin": 3})


def load_decisions(path: Path = LINK_DECISIONS) -> pd.DataFrame:
    """Load the manual decisions as strings, with blanks instead of NaN."""
    if not path.exists():
        return pd.DataFrame(columns=DECISION_COLUMNS)
    return pd.read_csv(path, dtype=str).fillna("")


def resolved_remunerations(
    candidates: pd.DataFrame, decisions: pd.DataFrame
) -> Set[str]:
    """Find the remuneration rows that no longer need review.

    A row is resolved when it has a 'match', a row-level decision (blank
    directory_id), or a decision for every one of its current candidates.

    Args:
        candidates (pd.DataFrame): Candidate pairs.
        decisions (pd.DataFrame): Manual decisions.

    Returns:
        Set[str]: Resolved remuneration ids.
    """
    resolved = set(decisions.loc[decisions["decision"] == "match", "remuneration_id"])
    resolved |= set(decisions.loc[decisions["directory_id"] == "", "remuneration_id"])

    decided_pairs = set(zip(decisions["remuneration_id"], decisions["directory_id"]))
    all_decided = (
        candidates.assign(
            decided=[
                pair in decided_pairs
                for pair in zip(
                    candidates["remuneration_id"], candidates["directory_id"]
                )
            ]
        )
        .groupby("remuneration_id")["decided"]
        .all()
    )
    return resolved | set(all_decided[all_decided].index)


def build_links(candidates: pd.DataFrame, decisions: pd.DataFrame) -> pd.DataFrame:
    """Combine manual matches with auto-accepted pairs not overridden by a decision.

    Args:
        candidates (pd.DataFrame): Candidate pairs.
        decisions (pd.DataFrame): Manual decisions.

    Returns:
        pd.DataFrame: Linked pairs with 'link_method' and 'score'.
    """
    decided_remunerations = set(decisions["remuneration_id"])
    auto = candidates[
        candidates["auto_accept"]
        & ~candidates["remuneration_id"].isin(decided_remunerations)
    ].assign(link_method=lambda df: "auto_" + df["tier"])

    manual = (
        decisions.loc[
            decisions["decision"] == "match", ["remuneration_id", "directory_id"]
        ]
        .merge(candidates[["remuneration_id", "directory_id", "score"]], how="left")
        .assign(link_method="manual")
    )
    columns = ["remuneration_id", "directory_id", "score", "link_method"]
    return pd.concat([auto[columns], manual[columns]], ignore_index=True)


# Columns shown to the reviewer, in order
QUEUE_COLUMNS = [
    "remuneration_id",
    "rem_name",
    "remuneration",
    "rank",
    "directory_id",
    "dir_name",
    "title",
    "department",
    "score",
    "tier",
    "n_candidates",
    "n_dir_candidates",
]


def run(
    remunerations_path: Path = REMUNERATIONS,
    directory_path: Path = DIRECTORY,
    decisions_path: Path = LINK_DECISIONS,
    candidates_path: Path = LINK_CANDIDATES,
    review_queue_path: Path = REVIEW_QUEUE,
    output: Path = PROFESSOR_REMUNERATIONS,
) -> Dict[str, object]:
    """Link remuneration rows to directory entries and write the review queue.

    Writes every candidate pair, the pairs still needing a decision, and the
    final linked table (auto-accepted pairs plus manual matches).

    Args:
        remunerations_path (Path): Processed remuneration table.
        directory_path (Path): Processed directory table.
        decisions_path (Path): Manual decisions, applied before auto-accepting.
        candidates_path (Path): Where to write every candidate pair.
        review_queue_path (Path): Where to write the pairs needing review.
        output (Path): Where to write the linked table.

    Returns:
        Dict[str, object]: Summary counts of the linkage.
    """
    remunerations = pd.read_csv(remunerations_path)
    directory = pd.read_csv(directory_path)
    nicknames = load_nicknames()
    decisions = load_decisions(decisions_path)

    candidates = generate_candidates(remunerations, directory, nicknames)

    rem_columns = remunerations[["id", "name", "remuneration", "expenses"]].rename(
        columns={"id": "remuneration_id", "name": "rem_name"}
    )
    dir_columns = directory[
        ["directory_id", "raw_name", "title", "department", "location"]
    ].rename(columns={"raw_name": "dir_name"})
    labelled = candidates.merge(rem_columns, how="left").merge(dir_columns, how="left")
    candidates_path.parent.mkdir(parents=True, exist_ok=True)
    labelled.sort_values(["rem_name", "rank"]).to_csv(candidates_path, index=False)

    # Review queue: unresolved remuneration rows that weren't auto-accepted
    resolved = resolved_remunerations(candidates, decisions)
    auto_accepted = set(candidates.loc[candidates["auto_accept"], "remuneration_id"])
    queue = labelled[
        ~labelled["remuneration_id"].isin(resolved | auto_accepted)
    ].sort_values(["rem_name", "remuneration_id", "rank"])
    queue = queue[QUEUE_COLUMNS].assign(decision="", note="")
    queue.to_csv(review_queue_path, index=False)

    # Final linked table
    links = build_links(candidates, decisions)
    linked = links.merge(rem_columns, how="left").merge(dir_columns, how="left")
    linked = linked.rename(columns={"rem_name": "name", "dir_name": "directory_name"})
    output.parent.mkdir(parents=True, exist_ok=True)
    linked.sort_values("name").to_csv(output, index=False)

    return {
        "remuneration_rows": len(remunerations),
        "with_candidate": candidates["remuneration_id"].nunique(),
        "auto_accepted": len(auto_accepted),
        "resolved_manually": len(resolved),
        "queued_people": queue["remuneration_id"].nunique(),
        "queued_pairs": len(queue),
        "directory_rows": len(directory),
        "directory_unmatched": int(
            (~directory["directory_id"].isin(candidates["directory_id"])).sum()
        ),
        "linked": len(linked),
        "by_method": linked["link_method"].value_counts().to_dict(),
        "shared_directory_rows": int(
            linked["directory_id"].duplicated(keep=False).sum()
        ),
        "output": output,
    }
