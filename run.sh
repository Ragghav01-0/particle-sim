#!/bin/bash
# Starts the simulator, installing it first if needed. Options go to src/app.py.
# No cd here, so a relative --shot path is saved where you run this from.
DIR="$(cd "$(dirname "$0")" && pwd)" || exit 1
PY="$DIR/.venv/bin/python"

"$PY" -c 'import sys
from importlib.util import find_spec
sys.exit(not all(map(find_spec, ("glfw", "imgui_bundle", "moderngl", "numpy", "scipy"))))' 2>/dev/null ||
  "$DIR/install.sh" || exit 1

exec "$PY" "$DIR/src/app.py" "$@"
