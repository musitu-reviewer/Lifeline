#!/usr/bin/env bash
set -euo pipefail
[[ $# == 2 && "$1" != "$2" ]] || { echo 'Usage: sync.sh SOURCE DESTINATION' >&2; exit 2; }
source_url=$1
dest_url=$2
export GIT_TERMINAL_PROMPT=0
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
# Mirror clone is local only; never use mirror/force/prune when pushing.
git clone --quiet --mirror -- "$source_url" "$work/repo"
git -C "$work/repo" fsck --full --no-dangling
# Only ordinary branches and tags; exclude provider-specific refs.
git -C "$work/repo" for-each-ref --format='%(objectname)%09%(refname)' refs/heads refs/tags | LC_ALL=C sort > "$work/source"
[[ -s "$work/source" ]] || { echo 'Empty source; refusing transfer' >&2; exit 1; }
mapfile -t refs < <(cut -f2 "$work/source")
specs=()
for ref in "${refs[@]}"; do specs+=("$ref:$ref"); done
# Atomic, non-forced updates; any rejected ref aborts the entire transfer.
git -C "$work/repo" push --atomic -- "$dest_url" "${specs[@]}"
git ls-remote --refs --heads --tags -- "$dest_url" | LC_ALL=C sort > "$work/dest"
missing=$(comm -23 "$work/source" "$work/dest")
[[ -z "$missing" ]] || { echo 'Hash parity failed:' >&2; printf '%s\n' "$missing" >&2; exit 1; }
printf 'Verified %s source refs; destination-only refs preserved.\n' "${#refs[@]}"
cat "$work/source"
