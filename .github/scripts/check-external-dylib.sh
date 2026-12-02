#!/usr/bin/env bash
set -euo pipefail
release="$(cd "$1" && pwd)"
fixture="$2"
scratch="$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/als-external-dylib.XXXXXX")"
trap 'rm -rf "$scratch"' EXIT
cp -R "$release" "$scratch/leak"
cp -R "$release/dylib" "$scratch/external"
ref="$(otool -L "$scratch/leak/als" | awk '/libicuuc/ {print $1}')"
name="$(basename "$ref")"
target="$scratch/external/$name"
[[ -f "$target" ]]
install_name_tool -change "$ref" "$target" "$scratch/leak/als"
codesign -f -s - "$scratch/leak/als"
leaked="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$target")"
for mode in startup completed-load; do
  args=()
  [[ "$mode" != startup ]] || args+=(--startup-only)
  if python3 .github/scripts/check-artifact-lsp.py "$scratch/leak/als" "$fixture" "${args[@]}" > "$scratch/audit.log" 2>&1; then
    cat "$scratch/audit.log"
    echo "::error::$mode audit accepted an external library"
    exit 1
  fi
  cat "$scratch/audit.log"
  grep -F "loaded from outside the archive and the OS: $leaked" "$scratch/audit.log"
  echo "$mode audit correctly rejected copied external ICU"
done
