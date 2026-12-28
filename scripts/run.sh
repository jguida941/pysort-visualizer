#!/usr/bin/env bash

# The same start as scripts/run.py. PYTHON selects the Python that makes the environment.
set -Eeuo pipefail

SCRIPTS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${PYTHON:-python3}" "$SCRIPTS/run.py"
