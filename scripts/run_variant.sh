#!/bin/bash
# Runs harnesses/opencode with variants/<name>.yaml as submission.yaml (e.g. another model):
#   scripts/run_variant.sh hydrogen [eval/run.py options, default --tasks wind-diaphragm-shear]
# Builds a copy in /tmp/opencode-<name> (the kit needs submission.yaml at the folder's root).
set -euo pipefail
name=$1; shift
src="$(cd "$(dirname "$0")/../harnesses/opencode" && pwd)"
dst=/tmp/opencode-$name
rm -rf "$dst"; mkdir -p "$dst"
(cd "$src" && git ls-files -z | xargs -0 -I{} cp --parents {} "$dst/")
cp "$src/variants/$name.yaml" "$dst/submission.yaml"
rm -rf "$dst/variants"
cd "${PLE_DIR:-$HOME/ple}"
args=("$@"); [ ${#args[@]} -eq 0 ] && args=(--tasks wind-diaphragm-shear --no-export)
exec uv run python eval/run.py "$dst" --env-file local.env "${args[@]}"
