#!/usr/bin/env bash
# Cria um venv com Blender (módulo bpy) + dependências. O bpy 5.3 exige Python 3.13.
set -e
ENVDIR="${ENVDIR:-$PWD/.venv-obj}"
command -v uv >/dev/null || pip install uv
uv venv --python 3.13 "$ENVDIR"
uv pip install --python "$ENVDIR/bin/python" "bpy>=5.1" numpy scipy pillow pyinstantmeshes "google-genai>=3.8.0"
"$ENVDIR/bin/python" -c "import bpy;print('bpy',bpy.app.version_string)"
echo "export PY=$ENVDIR/bin/python"
