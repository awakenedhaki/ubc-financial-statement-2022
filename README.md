# FY22 UBC Financial Statement

This repo explores the distribution of UBC employee remunerations.

The University of British Columbia (UBC) releases financial statements each year reflecting the assets, liabilities, revenues and expenses of UBC within a fiscal year. UBC also provides unaudited supplemental information about the remunerations of UBC employees that earn greater than 75,000 CAD.

The financial reports can be found here: <https://finance.ubc.ca/reporting-planning-analysis/financial-reports>

## Project structure

```
├── requirements.txt
├── Makefile                # pipeline entry points
├── config.toml             # page sections and table measurements of the PDF
├── ubc_salaries/            # pipeline code, run from the repo root
│   ├── paths.py            # every input and output location
│   ├── remunerations/
│   │   ├── extract.py      # PDF -> data/interim/raw_remunerations.csv
│   │   └── process.py      # -> data/processed/all_remunerations.csv
│   ├── directory.py        # directory HTML -> data/processed/professor_directory.csv
│   ├── names.py            # name parsing and normalization
│   ├── identifiers.py      # ids that are stable across runs
│   ├── linkage.py          # fuzzy linkage -> data/processed/professor_remunerations.csv
│   ├── review.py           # manual curation of the review queue
│   └── cli.py              # command-line entry point used by the Makefile
├── analysis/               # R visualizations of the processed data
├── tests/
├── data/
│   ├── raw/                # source documents, never modified
│   ├── interim/            # intermediate outputs, safe to regenerate
│   ├── processed/          # analysis-ready tables
│   ├── manual/             # hand-curated decisions (tracked in git)
│   └── reference/          # lookup tables such as nicknames (tracked in git)
├── figures/
└── docs/
```

Only `data/manual/` and `data/reference/` are tracked; the remaining data must be placed in `data/raw/`.

## Usage

```sh
make install     # create .venv and install requirements.txt
make all         # process the tables and link names (re-runs only what changed)
make review      # curate the review queue interactively
make link        # re-apply decisions after reviewing
make test
make figures     # requires R with here, scales and tidyverse
```

Extracting the table from the PDF (`make extract`) needs Java for `tabula-py`. The extracted table is already provided in `data/interim/`.

The same steps can be run directly with `python -m ubc_salaries.cli extract | process | link | review`.

## Linking remunerations to the professor directory

The remuneration table and the professor directory share no identifier, so they are linked by name. Names differ in order (`Last, First` vs `First Last`), honorifics (`Adams Dr Robert L D`), initials, nicknames (`Bill` vs `William`) and encoding, so linkage is fuzzy and one-to-many, followed by manual curation.

- `names.py` parses names into surname and given-name tokens; ambiguous directory names produce several readings.
- `linkage.py` blocks on surname, scores each pair, writes every candidate to `data/interim/link_candidates.csv` and auto-accepts a pair only when it is an exact/strong match that beats every competitor by a margin and neither name is duplicated. Everything else lands in `data/interim/review_queue.csv`.
- Review the queue with `make review` (`-1` none, `-2` unsure, `-3` quit and resume later), or fill the `decision` column of the queue in a spreadsheet and run `python -m ubc_salaries.cli review --from-sheet <file>`.
- Decisions (`match`, `no_match`, `unsure`) are stored in `data/manual/link_decisions.csv` and override automatic links. Nicknames live in `data/reference/nicknames.csv`.
- The result is `data/processed/professor_remunerations.csv`, with a `link_method` column (`auto_exact`, `auto_strong`, `manual`).
