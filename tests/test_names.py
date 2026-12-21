"""Name parsing on real formats found in the directory and remuneration table."""

import pytest

from ubc_salaries.names import (
    ParsedName,
    parse_directory_name,
    parse_remuneration_name,
)


@pytest.mark.parametrize(
    "raw_name, surname, given",
    [
        ("Adams Dr Robert L D", ("adams",), ("robert", "l", "d")),
        ("Ali A. Abdi", ("abdi",), ("ali", "a")),
        ("Juan AbellÃ³", ("abello",), ("juan",)),
        ("Abelló, Dr. Juan", ("abello",), ("juan",)),
        ("Freeman, Dr. Roger, D.", ("freeman",), ("roger", "d")),
        ("Akdag, Dr. Sare, PhD", ("akdag",), ("sare",)),
        ("Lee. Dr. C.Y. Gregory", ("lee",), ("c", "y", "gregory")),
        ("Henderson Ms Angela", ("henderson",), ("angela",)),
        ("Shaw Dr Christopher, A.", ("shaw",), ("christopher", "a")),
        ("Chatman, Stephen Dr.", ("chatman",), ("stephen",)),
        ("O'Connor Dr Russell James", ("oconnor",), ("russell", "james")),
        ("Dr Robert A Adams", ("adams",), ("robert", "a")),
        ("Kogila Adam-moodley", ("adam", "moodley"), ("kogila",)),
    ],
)
def test_directory_first_reading(raw_name, surname, given):
    """The expected (surname, given) split is among the readings of the name."""
    readings = parse_directory_name(raw_name)
    assert ParsedName(surname, given) in [
        ParsedName(r.surname, r.given) for r in readings
    ]


def test_multi_word_surname_is_an_alternative_reading():
    readings = parse_directory_name("Arleni Karina Abanto Salguero")
    surnames = {r.surname for r in readings}
    assert ("salguero",) in surnames
    assert ("abanto", "salguero") in surnames


def test_parentheticals():
    (reading,) = parse_directory_name("Glick, Dr Frederick P (Ned)")
    assert reading.given == ("frederick", "p")
    assert reading.nicknames == ("ned",)

    surnames = {
        r.surname for r in parse_directory_name("Dr Rafeef Garbi (née Abugharbieh)")
    }
    assert ("abugharbieh",) in surnames

    readings = parse_directory_name("Bonnie Craig (retired)")
    assert all(r.nicknames == () for r in readings)


def test_remuneration_name():
    parsed = parse_remuneration_name("Abanto Salguero", "Arleni Karina")
    assert parsed.surname_key == "abantosalguero"
    assert parsed.given == ("arleni", "karina")
    assert parse_remuneration_name("d'Arcy", "Mitch").surname == ("darcy",)


@pytest.mark.parametrize("raw_name", ["METZER DAVID", "Cockcroft Steven"])
def test_surname_first_without_honorific_is_an_alternative_reading(raw_name):
    first, last = raw_name.casefold().split()
    readings = {(r.surname, r.given) for r in parse_directory_name(raw_name)}
    assert ((first,), (last,)) in readings
    assert ((last,), (first,)) in readings


def test_honorific_prefix_keeps_first_last_order_only():
    readings = parse_directory_name("Dr Joel S Feldman")
    assert all(r.surname[-1] == "feldman" for r in readings)
