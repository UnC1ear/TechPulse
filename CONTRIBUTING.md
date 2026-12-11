# Contributing to TechPulse

Thank you for helping improve **TechPulse**! Contributions of new primary sources, parser fixes, provider integrations, documentation improvements, and bug fixes are very welcome.

## Development Setup

```sh
git clone https://github.com/UnC1ear/TechPulse.git
cd TechPulse
python -m venv .venv
source .venv/bin/activate  # PowerShell: .venv\Scripts\Activate.ps1
pip install -e .
```

Run the test suite and CLI checks locally before opening a pull request:

```sh
python -m unittest discover -s tests -v
python -m src.cli doctor
python -m src.cli site --include-examples --output-dir .test-output/site
```

## Adding a New Data Source or AI Lab

1. Most sources can be added directly in `config.yaml` (`youtube.channels`, `bilibili.ups`, `github.watched_repos`, or `ai_monitor.labs`).
2. Verify that every URL, RSS endpoint, GitHub org, or Hugging Face org resolves cleanly and produces minimal noise.
3. If adding a parser change in `src/fetchers/`, include mocked unit tests in `tests/` so CI stays deterministic and offline-safe.

## Pull Request Guidelines

- Keep changes focused and preserve existing `# SPDX-License-Identifier: AGPL-3.0-only` license headers on new Python files.
- Never commit `.env`, API keys, cookies, `state/`, `archive/`, or personal logs.
- Ensure all unit tests pass (`python -m unittest discover -s tests -v`).
