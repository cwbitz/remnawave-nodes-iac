#!/bin/sh
# Print the Python interpreter of the installed ansible-core.
# Helper scripts that import ansible run under it, because the control node's
# system python3 has no ansible module.
set -eu

find_binary() {
    name=$1
    if command -v mise >/dev/null 2>&1; then
        if path=$(mise which "$name" 2>/dev/null) && [ -n "$path" ]; then
            printf '%s\n' "$path"
            return 0
        fi
    fi
    command -v "$name" 2>/dev/null || true
}

for name in ansible-playbook ansible-vault; do
    real=$(find_binary "$name")
    if [ -z "$real" ] || [ ! -f "$real" ]; then
        continue
    fi
    interpreter=$(sed -n '1s/^#!//p' "$real" | awk '{print $1}')
    if [ -n "$interpreter" ] && [ -x "$interpreter" ]; then
        printf '%s\n' "$interpreter"
        exit 0
    fi
done

command -v python3
