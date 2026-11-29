"""Helpers for validating local development setup documentation."""

from __future__ import annotations

from pathlib import Path

REQUIRED_README_SECTIONS = (
    "## Prerequisites",
    "## Local development setup",
    "## Running tests",
    "## Environment variables",
    "## Contributing",
)

REQUIRED_ENV_KEYS = (
    "SENTRY_DSN",
    "HARBORLINE_ENV",
)


def repo_root() -> Path:
    """Return the Harborline repository root (parent of the package)."""
    return Path(__file__).resolve().parent.parent


def readme_path() -> Path:
    return repo_root() / "README.md"


def env_example_path() -> Path:
    return repo_root() / "env.example"


def missing_readme_sections(text: str | None = None) -> list[str]:
    """Return required README headings that are absent from ``text``."""
    content = text if text is not None else readme_path().read_text(encoding="utf-8")
    return [section for section in REQUIRED_README_SECTIONS if section not in content]


def missing_env_example_keys(text: str | None = None) -> list[str]:
    """Return required env keys missing from ``env.example``."""
    content = text if text is not None else env_example_path().read_text(encoding="utf-8")
    present = {
        line.split("=", 1)[0].strip()
        for line in content.splitlines()
        if line.strip() and not line.strip().startswith("#") and "=" in line
    }
    return [key for key in REQUIRED_ENV_KEYS if key not in present]


def validate_local_dev_docs() -> None:
    """Raise ``ValueError`` if local-dev docs are incomplete."""
    missing_sections = missing_readme_sections()
    if missing_sections:
        raise ValueError(f"README missing sections: {', '.join(missing_sections)}")
    missing_keys = missing_env_example_keys()
    if missing_keys:
        raise ValueError(f"env.example missing keys: {', '.join(missing_keys)}")
