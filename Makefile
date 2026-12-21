PYTHON ?= .venv/bin/python
CLI    := $(PYTHON) -m ubc_salaries.cli

RAW_REMUNERATIONS := data/interim/raw_remunerations.csv
PROCESSED         := data/processed/all_remunerations.csv data/processed/professor_directory.csv
LINKED            := data/processed/professor_remunerations.csv

.PHONY: all install extract process link review figures test format clean

all: $(LINKED)

install:
	python3 -m venv .venv
	$(PYTHON) -m pip install -r requirements.txt

# Needs Java; the extracted table is already in data/interim/
extract:
	$(CLI) extract

$(PROCESSED): $(RAW_REMUNERATIONS) data/raw/raw_professor_directory.html
	$(CLI) process

process: $(PROCESSED)

$(LINKED): $(PROCESSED) data/manual/link_decisions.csv data/reference/nicknames.csv
	$(CLI) link

link:
	$(CLI) link

review:
	$(CLI) review

figures: $(PROCESSED)
	Rscript analysis/all_remunerations.R

test:
	$(PYTHON) -m pytest -q

format:
	$(PYTHON) -m black ubc_salaries tests

# Removes only regenerable outputs; raw, manual and reference data are kept
clean:
	rm -f data/interim/link_candidates.csv data/interim/review_queue.csv $(PROCESSED) $(LINKED)
