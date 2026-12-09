#!/usr/bin/env bash
set -euo pipefail

usage="usage: stamp-version.sh <version> <package.json>"
version=${1:?$usage}
file=${2:?$usage}

sed -i -E '0,/^([[:space:]]*"version"[[:space:]]*:[[:space:]]*)"[^"]*"/s//\1"'"${version#v}"'"/' "$file"
grep -q "\"version\": *\"${version#v}\"" "$file" || {
  echo "could not stamp $file" >&2
  exit 1
}
