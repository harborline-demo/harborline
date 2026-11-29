"""Tests for local development documentation completeness."""

from __future__ import annotations

import pytest

from harborline.devsetup import (
    REQUIRED_ENV_KEYS,
    REQUIRED_README_SECTIONS,
    env_example_path,
    missing_env_example_keys,
    missing_readme_sections,
    readme_path,
    validate_local_dev_docs,
)


def test_readme_exists_and_covers_required_sections() -> None:
    path = readme_path()
    assert path.is_file(), "README.md must exist at the repo root"
    missing = missing_readme_sections()
    assert missing == [], f"README missing sections: {missing}"


def test_env_example_lists_required_keys() -> None:
    path = env_example_path()
    assert path.is_file(), "env.example must exist at the repo root"
    missing = missing_env_example_keys()
    assert missing == [], f"env.example missing keys: {missing}"


def test_validate_local_dev_docs_passes_for_repo() -> None:
    validate_local_dev_docs()


def test_missing_readme_sections_detects_gaps() -> None:
    incomplete = "# harborline\n\n## Prerequisites\n"
    missing = missing_readme_sections(incomplete)
    assert "## Local development setup" in missing
    assert len(missing) == len(REQUIRED_README_SECTIONS) - 1


def test_missing_env_example_keys_detects_gaps() -> None:
    incomplete = "SENTRY_DSN=\n"
    missing = missing_env_example_keys(incomplete)
    assert missing == ["HARBORLINE_ENV"]
    assert set(REQUIRED_ENV_KEYS) - {"SENTRY_DSN"} == set(missing)


def test_validate_local_dev_docs_raises_on_incomplete_readme(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    readme = tmp_path / "README.md"
    readme.write_text("# empty\n", encoding="utf-8")
    (tmp_path / "env.example").write_text("SENTRY_DSN=\nHARBORLINE_ENV=\n", encoding="utf-8")
    monkeypatch.setattr("harborline.devsetup.readme_path", lambda: readme)
    monkeypatch.setattr("harborline.devsetup.env_example_path", lambda: tmp_path / "env.example")
    with pytest.raises(ValueError, match="README missing sections"):
        validate_local_dev_docs()
