# harborline

Internal tooling for Harborline's shipment-tracking platform.

## Prerequisites

- Python 3.11 or newer
- `pip` (comes with Python)
- A Harborline Sentry project DSN for local error reporting (optional for unit tests)

## Local development setup

1. Clone the repository and enter it:

   ```bash
   git clone git@github.com:harborline-demo/harborline.git
   cd harborline
   ```

2. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```

3. Install runtime dependencies:

   ```bash
   pip install -r requirements.txt
   pip install pytest
   ```

4. Copy the example environment file and fill in local values (never commit `.env`):

   ```bash
   cp env.example .env
   ```

5. Confirm the package imports cleanly:

   ```bash
   python -c "import harborline; print('ok')"
   ```

## Running tests

```bash
pytest -q
```

## Exercise script

After implementing service code paths, you can exercise them (and report failures to Sentry) with:

```bash
export SENTRY_DSN=...   # or load from .env
python scripts/exercise.py
```

The script loads callables from `harborline.exercises.EXERCISES`. An empty list is a no-op success; add exercises as features land.

## Environment variables

| Variable         | Required for        | Description                                      |
|------------------|---------------------|--------------------------------------------------|
| `SENTRY_DSN`     | `scripts/exercise.py` | Sentry DSN for Harborline's error project      |
| `HARBORLINE_ENV` | optional            | Sentry environment tag (default: `production`)   |
| `GITHUB_SHA`     | optional            | Release identifier sent to Sentry                |

## Contributing

- Create a branch named after the Jira key (for example `HARB-7-short-description`).
- Keep changes small and include tests.
- Open a PR against `main`; do not push directly to `main`.
