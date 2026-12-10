---
document: installation
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# Installing OASIOS

This page gets OASIOS running on your own computer. Everything runs locally: scenarios are written by a language model on your machine, and the data is stored in a local SQLite file. For what to do next, see `docs/USER_GUIDE.md`.

---

## 1. What you need

| Requirement | Notes |
|---|---|
| **Python 3.10 or newer** | Check with `python3 --version` |
| **Ollama** | The local model runtime. Download from ollama.com |
| **A language model** | The default is `Gemma3:4b`. A 4B model needs about 4 to 8 GB of memory, and more for larger models |
| **Disk space** | A few GB for the model, plus the database and snapshots (snapshots and backups grow over time) |
| **Internet** | Only for installation, pulling models and collecting signals. Generation and analysis work offline |
| **git (optional)** | Needed to record the commit in report headers |

Operating systems: Linux, macOS and Windows. Examples below use a Linux or macOS shell. Windows notes are marked.

---

## 2. Install

### Step 1: Get the project
```bash
git clone https://github.com/oasios-observatory/oasios.git
cd oasios
```
Or unzip the project archive and open a terminal in the project folder (the one containing `main.py`).

### Step 2: Create a virtual environment
```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
```

### Step 3: Install the dependencies
```bash
pip install -r requirements-lock.txt     # pinned versions (recommended)
# or editable install from pyproject.toml:
pip install -e ".[dev,api]"
```
`pyproject.toml` is the single source of truth for dependencies (`requirements.txt` points to `-e .[dev]`, and `api` adds `fastapi` and `uvicorn` for the REST server). To regenerate `requirements-lock.txt`:
```bash
pip install -e ".[dev,api]"
pip freeze --exclude-editable > requirements-lock.txt
```

### Step 4: Create your settings file
```bash
cp .env.example .env               # Windows: copy .env.example .env
```
Edit `.env` if needed:
```
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=Gemma3:4b
DATABASE_PATH=data/oasios.db
LOG_LEVEL=INFO
```
Never commit `.env` to version control.

### Step 5: Install and start Ollama
1. Install Ollama from ollama.com.
2. Pull the default model:
   ```bash
   ollama pull Gemma3:4b
   ```
3. Make sure the server is running. It starts automatically on many systems. If not:
   ```bash
   ollama serve
   ```

### Step 6: Check the setup
```bash
python main.py health --check-ollama
```
You should see the database status, resource information and a successful connection to Ollama. If the database file does not exist yet, it is created on first use.

### Step 7: Start the dashboard
```bash
python main.py dashboard
```
Open the address it prints (default `http://localhost:8501`). To use another port: `python main.py dashboard --port 8502`.

---

## 3. First run

1. Open **Source Governance** and review at least one source (see the user guide).
2. Run `python main.py collect --all-reviewed`, or use **Scrape & Ingest Signals** on the **Signals** page.
3. Open **Experiments** and run a small speculative experiment with a count of 1 or 2 to check that the model writes a scenario.
4. Open **Scenarios** to read it.

If Step 3 fails with a model error, see Troubleshooting below.

---

## 4. Configuration files

| File | Purpose |
|---|---|
| `.env` | Local settings (host, model, database path). Not committed |
| `config/ollama.json` | Ollama host, default model, timeout, retries, temperature, context length |
| `config/models.json` | Model options |
| `config/database.json` | Database path |
| `config/settings.json` | Application, validation, logging and influence-model settings |
| `config/experiments.json` | Experiment defaults |
| `config/source_registry.json`, `config/sources.yaml` | The source registry (kept in sync with the database) |
| `config/indicators.yaml` | World indicator definitions |
| `config/adequacy.yaml` | Thresholds for indicator adequacy |
| `config/consistency_matrix*.yaml` | The human-rated consistency matrix and its versions |
| `config/refresh.yaml` | Scheduled refresh settings |
| `config/composition*.yaml` | Composition rules and exclusions (multi-ASI) |
| `config/multi_asi_strata.yaml` | Sampling quotas for multi-ASI runs |
| `config/schemas/` | JSON schemas for parameters, scenarios, signals and experiments |

Changing a file that affects generation (for example the influence model, matrix or prompts) changes results. Record the version when you do.

---

## 5. The database

- Default location: `data/oasios.db` (SQLite).
- Schema changes are numbered SQL files in `database/migrations/`. Pending migrations are applied by the application without data loss.
- **Back up before upgrading.** Copy the file:
  ```bash
  cp data/oasios.db data/oasios.db.bak-$(date +%Y%m%d)
  ```
- Scripts that change data run as a dry run by default, make a backup first, and are safe to run twice. Always try them on a copy.
- Snapshots are stored under `data/snapshots/`. Do not edit them.

---

## 6. Updating

1. Back up `data/oasios.db`.
2. Pull the new version (`git pull`) or unpack the new archive over a copy.
3. Reinstall dependencies: `pip install -r requirements-lock.txt`.
4. Run `python main.py health`.
5. Run the tests if you changed anything: `pytest`.
6. Start the dashboard and check **Dashboard** for the integrity audit.

---

## 7. Running the tests (optional)

```bash
pip install pytest pytest-cov ruff black
pytest -q
ruff check .
black --check .
```
The tests do not need Ollama or a network. A full run takes several minutes.

---

## 8. Scheduling weekly collection

The dashboard cannot schedule jobs, so use your operating system's scheduler. Examples for cron, systemd and Windows Task Scheduler are in `docs/scheduling.md`. The command is:
```bash
python main.py collect --all-reviewed
```
Only reviewed sources run. The machine must be on at the scheduled time.

---

## 9. Troubleshooting

| Problem | What to try |
|---|---|
| `python: command not found` | Use `python3`, or install Python 3.10+. On Windows, tick "Add Python to PATH" in the installer |
| `pip install` fails on a pinned version | Use `requirements.txt`, or update pip: `python -m pip install --upgrade pip` |
| Dashboard won't open | Check the printed address, try another port, and make sure the virtual environment is active |
| No models listed on **Experiments** | Ollama is not running or has no model. Run `ollama serve`, `ollama pull Gemma3:4b`, then `python main.py health --check-ollama` |
| Model is very slow or runs out of memory | Use a smaller model, close other programs, and keep **Cold start (keep_alive=0)** on |
| Connection refused to `localhost:11434` | Ollama is not running, or `OLLAMA_HOST` in `.env` is wrong |
| Database locked | Another process (a scheduled collection or a second dashboard) is writing. Wait, or close it |
| Schema or migration error | Restore your backup, update the code, and run `python main.py health` |
| Report refuses to run | Uncommitted changes. Commit them, or pass `--allow-dirty` for a private draft |
| Signals missing after a collection | See `python main.py alerts --status open` and `python main.py coverage` |

---

## 10. Uninstalling

Delete the project folder and the virtual environment. To remove models, run `ollama rm <model>`. Your database file contains all stored scenarios, signals and claims, so keep a copy if you may need them.
---

## Docker (optional)

Build the image (excludes `data/`, `.env`, and backups via `.dockerignore`):
```bash
docker build -t oasios .
```

Run the Streamlit UI with a mounted `data/` volume and Ollama reached over the network:
```bash
docker run --rm -p 8501:8501 \
  -v "$(pwd)/data:/app/data" \
  -e OLLAMA_HOST=http://host.docker.internal:11434 \
  --add-host=host.docker.internal:host-gateway \
  oasios
```

Run CLI commands (for example `health` or `collect`) against the same mounted `data/` volume:
```bash
docker run --rm \
  -v "$(pwd)/data:/app/data" \
  -e OLLAMA_HOST=http://host.docker.internal:11434 \
  --add-host=host.docker.internal:host-gateway \
  oasios python main.py health --check-ollama
```

---

## Post-Install Verification

Verify database migrations, Ollama connectivity, and documentation consistency:

```bash
python main.py health --check-ollama
python tools/check_docs.py
python main.py report --type monitoring --output reports/monitoring.pdf
```
