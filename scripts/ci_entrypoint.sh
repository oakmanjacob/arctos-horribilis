#!/usr/bin/env sh
set -eu

if [ -f uv.lock ] && [ -f pyproject.toml ]; then
    targets=""
    for dir in src app tests; do
        if [ -d "$dir" ]; then
            targets="$targets $dir"
        fi
    done

    echo "==> Running ruff check (uv)"
    # shellcheck disable=SC2086
    uv run ruff check $targets
    echo "==> Running pytest (uv)"
    uv run pytest -v
else
    echo "==> Running unittest discovery"
    python -m unittest discover -v
fi
