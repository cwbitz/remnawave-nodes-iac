#!/bin/sh
# Print the Python interpreter of the installed ansible-core.
# It is used to run scripts that import ansible.parsing.vault without going
# through the ansible-vault CLI (which loads the deprecated DSA module).
set -eu

if command -v mise >/dev/null 2>&1; then
    real=$(mise which ansible-vault 2>/dev/null || command -v ansible-vault)
else
    real=$(command -v ansible-vault)
fi

python=$(sed -n '1s/^#!//p' "$real" 2>/dev/null | sed 's/ -E$//')
if [ -n "${python:-}" ] && [ -x "$python" ]; then
    printf '%s\n' "$python"
    exit 0
fi

command -v python3
