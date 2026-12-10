.PHONY: install test lint format docs-check run-ui collect clean archive

PYTHON ?= python3

install:
	$(PYTHON) -m pip install -e ".[dev,api]"

test:
	pytest -q -n auto -p no:cacheprovider tests

lint:
	ruff check . && black --check .

format:
	ruff check --fix --select I . && black .

docs-check:
	$(PYTHON) tools/check_docs.py

run-ui:
	$(PYTHON) main.py dashboard

collect:
	$(PYTHON) main.py collect --all-reviewed

archive:
	$(PYTHON) tools/make_release_archive.py

clean:
	find . -type d -name "__pycache__" -prune -exec rm -rf {} +
	rm -rf .pytest_cache .ruff_cache .coverage htmlcov dist build *.egg-info
