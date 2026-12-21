"""Parse names from both sources into comparable surname and given-name tokens.

The remuneration table always prints "Surname, Given Names", so its names only
need normalizing. The directory has no consistent format, for example:

    "Abelló, Dr. Juan"            "Dr Robert A Adams"
    "Adams Dr Robert L D"         "Kogila Adam-moodley"
    "Freeman, Dr. Roger, D."      "METZER DAVID"
    "Glick, Dr Frederick P (Ned)" "Dr Rafeef Garbi (née Abugharbieh)"

so a directory name is parsed into every plausible reading and the linkage step
keeps whichever reading matches best.

Normalization fixes mojibake, strips accents and casefolds, and drops honorifics
and degrees, so "Dr. Matías Salibián-barrera" and "Salibian-Barrera, Matias"
compare equal.
"""

import re
import unicodedata

from dataclasses import dataclass, field
from typing import List, Tuple

from ftfy import fix_text

HONORIFICS = {"dr", "prof", "professor", "mr", "mrs", "ms", "miss", "mx"}
SUFFIXES = {"phd", "md", "jr", "sr", "ii", "iii", "iv", "frcpc", "frcsc", "msc"}
# Parentheticals starting with these hold a former surname: "(née Abugharbieh)"
MAIDEN_NAME_MARKERS = {"nee", "née", "born"}
# Parentheticals containing these are employment notes, not names: "(on Leave)"
STATUS_WORDS = {"leave", "retired", "emeritus", "emerita", "deceased", "sabbatical"}
# Longest surname tried when the order of a name is ambiguous
MAX_SURNAME_TOKENS = 3


@dataclass(frozen=True)
class ParsedName:
    """A name split into normalized surname and given-name tokens.

    `nicknames` holds names given in parentheses in the directory, e.g. "ned" in
    "Glick, Dr Frederick P (Ned)", which are matched like first names.
    """

    surname: Tuple[str, ...]
    given: Tuple[str, ...]
    nicknames: Tuple[str, ...] = field(default=())

    @property
    def surname_key(self) -> str:
        """Surname without spaces, so "abu laban" and "abulaban" compare equal."""
        return "".join(self.surname)


def normalize_text(string: str) -> str:
    """Fix mojibake, strip accents, casefold, and unify punctuation.

    Periods and hyphens become spaces so that "C.Y." and "Abu-Laban" split into
    tokens; apostrophes are dropped so "O'Connor" becomes "oconnor". Commas are
    kept because they mark where the surname ends.

    Args:
        string (str): Raw name text.

    Returns:
        str: Normalized text with single spaces between tokens.
    """
    string = fix_text(string)
    string = unicodedata.normalize("NFKD", string)
    string = "".join(c for c in string if not unicodedata.combining(c))
    string = string.casefold()
    string = re.sub(r"['’`]", "", string)
    string = re.sub(r"[.\-_/]", " ", string)
    string = re.sub(r"[^a-z\s,]", " ", string)
    return re.sub(r"\s+", " ", string).strip()


def tokenize(string: str) -> List[str]:
    """Normalize a name fragment into tokens, without honorifics or degrees."""
    tokens = normalize_text(string).replace(",", " ").split()
    return [t for t in tokens if t not in HONORIFICS and t not in SUFFIXES]


def split_parentheticals(string: str) -> Tuple[str, List[str], List[str]]:
    """Remove parenthesized text and classify it as nickname or maiden name.

    Examples: "(Ned)" is a nickname, "(née Abugharbieh)" is a maiden name, and
    "(on Leave)" or "(retired)" is a status that is discarded.

    Args:
        string (str): Raw name possibly containing parentheses.

    Returns:
        Tuple[str, List[str], List[str]]: Name without parentheses, nickname
        tokens, and maiden surname tokens.
    """
    nicknames, maiden_names = [], []
    for content in re.findall(r"\(([^)]*)\)", string):
        tokens = normalize_text(content).replace(",", " ").split()
        if not tokens or set(tokens) & STATUS_WORDS:
            continue
        if tokens[0] in MAIDEN_NAME_MARKERS:
            maiden_names.append(tokens[1:])
        else:
            nicknames.extend(t for t in tokens if len(t) > 1)
    return re.sub(r"\([^)]*\)", " ", string), nicknames, maiden_names


def is_honorific(token: str) -> bool:
    """Whether a raw token is an honorific such as "Dr." or "Ms"."""
    return token.rstrip(".").casefold() in HONORIFICS


def surname_splits(tokens: List[str]) -> List[Tuple[List[str], List[str]]]:
    """Enumerate (surname, given) splits of a "First ... Last" name.

    The last 1 to MAX_SURNAME_TOKENS tokens are tried as the surname, skipping
    splits whose surname would start with a middle initial.

    Args:
        tokens (List[str]): Normalized name tokens in "First ... Last" order.

    Returns:
        List[Tuple[List[str], List[str]]]: Candidate (surname, given) splits.
    """
    if len(tokens) < 2:
        return [(tokens, [])]
    splits = []
    for k in range(1, min(MAX_SURNAME_TOKENS, len(tokens) - 1) + 1):
        surname, given = tokens[-k:], tokens[:-k]
        if k > 1 and len(surname[0]) == 1:
            continue
        splits.append((surname, given))
    return splits


def parse_remuneration_name(surname: str, given_name: str) -> ParsedName:
    """Parse a remuneration name, already split into surname and given names."""
    return ParsedName(tuple(tokenize(surname)), tuple(tokenize(given_name)))


def parse_directory_name(raw_name: str) -> List[ParsedName]:
    """Parse a raw directory name into one or more plausible readings.

    Handles the directory formats:
        "Last, Dr. First Middle[, PhD]"  -> surname before the comma
        "Last Dr First Middle"           -> surname before a mid-name honorific
        "Lee. Dr. C.Y. Gregory"          -> same, the period is a typo for a comma
        "Dr First Middle Last"           -> ambiguous surname length
        "First Middle Last"              -> ambiguous surname length
        "Last First"                     -> also tried when there is no honorific
    Parenthesized nicknames and maiden names add alternative readings.

    Args:
        raw_name (str): Name as it appears in the directory HTML.

    Returns:
        List[ParsedName]: Distinct readings, most likely first.
    """
    name, nicknames, maiden_names = split_parentheticals(fix_text(raw_name))
    name = name.strip().strip(",")

    splits: List[Tuple[List[str], List[str]]]
    raw_tokens = name.split()
    honorific_positions = [i for i, t in enumerate(raw_tokens) if is_honorific(t)]

    # An honorific before the first comma means surname-first, even when a comma
    # follows: in "Shaw Dr Christopher, A." the comma precedes an initial
    comma_position = next(
        (i for i, t in enumerate(raw_tokens) if "," in t), len(raw_tokens)
    )
    surname_first_honorific = (
        honorific_positions and 0 < honorific_positions[0] < comma_position
    )

    if "," in name and not surname_first_honorific:
        surname_part, given_part = name.split(",", 1)
        splits = [(tokenize(surname_part), tokenize(given_part))]
    elif surname_first_honorific:
        i = honorific_positions[0]
        splits = [
            (
                tokenize(" ".join(raw_tokens[:i])),
                tokenize(" ".join(raw_tokens[i + 1 :])),
            )
        ]
    else:
        tokens = tokenize(name)
        splits = surname_splits(tokens)
        if not honorific_positions:
            # Without a comma or honorific, "Cockcroft Steven" may be surname-first
            splits += [
                (tokens[:k], tokens[k:])
                for k in range(1, min(MAX_SURNAME_TOKENS, len(tokens) - 1) + 1)
                if len(tokens[k - 1]) > 1
            ]

    readings = []
    for surname, given in splits:
        readings.append(ParsedName(tuple(surname), tuple(given), tuple(nicknames)))
        for maiden in maiden_names:
            readings.append(ParsedName(tuple(maiden), tuple(given), tuple(nicknames)))
    return list(dict.fromkeys(r for r in readings if r.surname))
