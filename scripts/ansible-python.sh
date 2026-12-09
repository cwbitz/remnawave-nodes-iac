#!/bin/sh
# Print the interpreter that provides ansible-core, falling back to python3.
# The vault helpers import ansible.parsing.vault, so they need this interpreter
# instead of the ansible-vault CLI (which loads the deprecated DSA module).
set -eu

real=""
if command -v mise >/dev/null 2>&1; then
    real=$(mise which ansible-vault 2>/dev/null || true)
fi
if [ -z "$real" ]; then
    real=$(command -v ansible-vault || true)
fi

python=""
if [ -n "$real" ]; then
    python=$(sed -n '1s/^#!//p' "$real" 2>/dev/null | sed 's/ -E$//' || true)
fi
if [ -n "$python" ] && [ -x "$python" ]; then
    printf '%s\n' "$python"
else
    command -v python3 || printf '%s\n' python3
fi
