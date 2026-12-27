#!/usr/bin/env bash
set -euo pipefail
shopt -s globstar nullglob
files=(docs/**/*.mmd)
(( ${#files[@]} > 0 )) || { echo 'No diagrams'; exit 1; }
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
failed=0
for file in "${files[@]}"; do
  echo "== $file"
  target="$out/${file%.mmd}.svg"
  mkdir -p "$(dirname "$target")"
  npx --yes @mermaid-js/mermaid-cli@11.4.2 -i "$file" -o "$target" || { echo "Render failed: $file"; failed=1; }
done
exit "$failed"
