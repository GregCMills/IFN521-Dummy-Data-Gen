# dummy-data-gen

Course tooling for **IFN526**: define populations of synthetic participants, simulate their physiology during scripted drives, then collect **structured survey responses** by role-playing those personas through an LLM. Use the CLI or the **NiceGUI** web app.

## Demographic creation

Personas are generated from **`data/demographics.json`** (and optional per-group overrides in the study). Fields such as age, gender, personality, and custom attributes are produced with configurable rules—weighted draws, ranges, combinations of distributions, fixed pools, and similar modes—implemented in **`src/persona_generator.py`** backed by Pydantic models. Demographics drive both **who** answers surveys and **baseline physiology** (for example resting heart rate adjusted by age and gender).

## Heart rate generator

**`src/heart_rate_generator.py`** builds timeseries from named stress events (timing + BPM amplitude), layered on a resting baseline: event-shaped stress responses (Bateman-style rise/decay), **RSA** breathing oscillation, **Mayer waves**, and Gaussian noise. Groups can share one simulated cohort across multiple sequences so scenarios stay comparable. Results export as CSV-friendly records (`HeartRateOutputRecord`, batch/multi-group bundles). Configure defaults and example events in **`data/heart_rate_config.json`** or edit them in the web UI.

Optional **`data_analyse/`** (requires `--extra analyze`) plots HR minus resting, cohort summaries, and stress-score descriptive statistics from CSV snapshots using **`pandas`** and **`matplotlib`**.

## Survey

Studies combine demographics with **`data/study.json`** (groups, survey order, file references). **`src/pipeline.py`** generates personas, then **`src/llm_client.py`** calls an OpenRouter-compatible API via **`instructor`** so each persona receives survey prompts and returns answers validated as **Pydantic** structures (`src/models/survey.py`, dynamic response models). Single-survey runs load one JSON survey (e.g. **`data/survey.json`**). Outputs land under **`output/`** as CSV/JSON exports.

The **web UI** edits surveys, demographics, and heart-rate setups in one place, runs simulations, and surfaces charts and downloads (optional **`APP_PASSWORD`** gate—see **`src/web/auth.py`**).

## Requirements

- **Python 3.11+**
- **[uv](https://docs.astral.sh/uv/)** (recommended) or another PEP 517 installer

## Install

From the repository root:

```bash
uv sync
```

Analysis plots need the optional dependency group:

```bash
uv sync --extra analyze
```

Equivalent without uv:

```bash
pip install -e .
pip install -e ".[analyze]"
```

## Configuration

Create a `.env` file (or export variables) so the CLI and web simulations can reach the LLM:

| Variable | Purpose |
|----------|---------|
| `OPENROUTER_API_KEY` | API key for OpenRouter (required for survey runs) |

Default API base URL and model come from `config.json` / CLI flags (`--base-url`, `--model`, etc.).

For the web app, optional login password:

| Variable | Purpose |
|----------|---------|
| `APP_PASSWORD` | If set, used for simple password auth (see `src/web/auth.py`) |

## Usage

### Web UI

```bash
uv run python main.py --web
# or: uv run dummy-data-gen --web
```

Open `http://localhost:8080` (override with `--host` / `--port`).

### CLI — study mode (default)

Runs the study path from `config.json` (`study` key), or pass a file explicitly:

```bash
uv run python main.py --study data/study.json
```

### CLI — single survey

```bash
uv run python main.py --survey data/survey.json --count 20
```

Common overrides: `--config`, `--demographics`, `--count`, `--output`, `--model`, `--temperature`, `--concurrency`, `--api-key`, `--base-url`.

### Heart rate analysis (optional)

With `--extra analyze` installed:

```bash
uv run python data_analyse/analyse.py
```

Writes figures and `stress_score_descriptive_statistics.md` under `data_analyse/artifacts/`.