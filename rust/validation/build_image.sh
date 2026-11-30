#!/usr/bin/env bash
# Build ngiab-bmidriver-fork:f64-<commit> from a commit of the bmi-driver fork (default: f64-output).
# Usage: rust/validation/build_image.sh [commit] [bmi-driver repo path]
set -euo pipefail
here="$(cd "$(dirname "$0")/../.." && pwd)"
commit="${1:-f64-output}"
repo="${2:-$here/../../../../bmi-driver}"
[ -d "$repo/.git" ] || [ -f "$repo/.git" ] || repo="$here/../bmi-driver"
sha="$(git -C "$repo" rev-parse --short=7 "$commit")"
ctx="$(mktemp -d "${TMPDIR:-/tmp}/bmidriver-ctx.XXXXXX")"
trap 'rm -rf "$ctx"' EXIT
mkdir "$ctx/src-tree"
git -C "$repo" archive "$sha" | tar -x -C "$ctx/src-tree"
git -C "$repo" log -1 --format='bmi-driver %h %ad %s' --date=short "$sha" > "$ctx/src-tree/VERSION"
cp "$here/engine/bmi-driver-f64.Dockerfile" "$ctx/Dockerfile"
docker build -t "ngiab-bmidriver-fork:f64-$sha" "$ctx"
echo "built ngiab-bmidriver-fork:f64-$sha"
