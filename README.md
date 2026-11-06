# FY22 UBC Financial Statement

This repo explores the distribution of UBC employee remunerations.

The University of British Columbia (UBC) releases financial statements each year reflecting the assets, liabilities, revenues and expenses of UBC within a fiscal year. UBC also provides unaudited supplemental information about the remunerations of UBC employees that earn greater than 75,000 CAD.

The financial reports can be found here: <https://finance.ubc.ca/reporting-planning-analysis/financial-reports>

The project's codebase is structured in three main directories:

1. `scripts`: The scripts directory contains the code used for extracting, processing, and visualizing the data. Visualization is performed using `ggplot2`. The processing of data is a combination of the `tidyverse` and `pandas`.
2. `cli`: Command-line interfaces implemented using `click` to streamline manual corrections of the data sets being generated, such as `review_name_links.py` for curating name matches.
3. `tests`: Unit tests for the Python processing code, run with `pytest`.

## Linking remunerations to the professor directory

The remuneration table and the professor directory share no identifier, so they are linked by name. Names differ in order (`Last, First` vs `First Last`), honorifics (`Adams Dr Robert L D`), initials, nicknames (`Bill` vs `William`) and encoding, so linkage is fuzzy and one-to-many, followed by manual curation.

```sh
python scripts/process/remuneration_table_processing.py     # deterministic `id`
python scripts/process/professor_directory_table_processing.py  # deterministic `directory_id`, `raw_name`
python scripts/process/link_names.py                         # candidates, review queue, linked table
python cli/review_name_links.py                              # review the queue interactively
python cli/review_name_links.py --from-sheet <edited review_queue.csv>  # or ingest a spreadsheet
python scripts/process/link_names.py                         # re-run to apply decisions
```

- `scripts/process/name_normalization.py` parses names into surname and given-name tokens; ambiguous directory names produce several readings.
- `scripts/process/link_names.py` blocks on surname, scores each pair, writes every candidate to `data/tmp/link_candidates.csv` and auto-accepts a pair only when it is an exact/strong match that beats every competitor by a margin and neither name is duplicated. Everything else lands in `data/tmp/review_queue.csv`.
- Decisions (`match`, `no_match`, `unsure`) are stored in `data/manual/link_decisions.csv`, which is tracked in git and overrides automatic links. Nicknames live in `data/reference/nicknames.csv`.
- The result is `data/processed/professor_remunerations.csv`, with a `link_method` column (`auto_exact`, `auto_strong`, `manual`).

