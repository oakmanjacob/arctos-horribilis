#!/usr/bin/env sh
set -eu

if [ -f uv.lock ] && [ -f pyproject.toml ]; then
    echo "==> Running ruff check (uv)"
    uv run ruff check src app tests
    echo "==> Running pytest (uv)"
    uv run pytest -v
else
    echo "==> Running unittest discovery"
    python -m unittest discover -v
fi
