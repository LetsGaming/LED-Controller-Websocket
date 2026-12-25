#!/usr/bin/env bash
set -euo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
version=v0.0.0-test

fail() {
  echo "FAIL: $1" >&2
  exit 1
}

developer_config() {
  if [[ -f $repo/GUI/config.json ]]; then sha256sum <"$repo/GUI/config.json"; else echo absent; fi
}

printf '{\n  "name": "x",\n  "version": "2.0.0",\n  "dependencies": {"version": "9"}\n}\n' >"$work/package.json"
bash "$repo/deploy/stamp-version.sh" "$version" "$work/package.json"
grep -q '^  "version": "0.0.0-test",$' "$work/package.json" || fail "gui version is not stamped"
grep -q '"version": "9"' "$work/package.json" || fail "stamping changed another version"

before=$(developer_config)
bash "$repo/deploy/build-release.sh" "$version" "$work/out"
[[ $(developer_config) == "$before" ]] || fail "GUI/config.json changed"

(cd "$work/out" && sha256sum -c SHA256SUMS) || fail "checksum mismatch"

assets=(led-client.tar.gz led-server.tar.gz install.sh)
[[ -f $work/out/install.sh ]] || fail "install.sh is missing"
listed=$(awk '{print $2}' "$work/out/SHA256SUMS" | sort)
[[ $listed == "$(printf '%s\n' "${assets[@]}" | sort)" ]] || fail "SHA256SUMS does not list all assets"

check_archive() {
  local name=$1 component=$2 dir=$work/$1 entry
  shift 2
  mkdir "$dir"
  tar -xzf - -C "$dir" <"$work/out/$name.tar.gz"

  for entry in "$@" VERSION "$name.service" config_structure.json requirements.txt; do
    [[ -f $dir/$entry ]] || fail "$name: $entry is missing"
  done
  [[ $(cat "$dir/VERSION") == "$version" ]] || fail "$name: wrong VERSION"
  ! grep -q $'\r' "$dir/$name.service" || fail "$name: unit file has CRLF line endings"

  entry=$(cd "$dir" && find . \( -name tests -o -name config.json -o -name saved_animation.json \
    -o -name logs -o -name '*.log' -o -name __pycache__ -o -name .gitignore \) -print)
  [[ -z $entry ]] || fail "$name: unwanted files: $entry"

  while IFS= read -r entry; do
    entry=${entry#./}
    case $entry in
      VERSION | "$name.service" | web/*) ;;
      *) git -C "$repo" ls-files --error-unmatch -- "$component/$entry" >/dev/null 2>&1 ||
        fail "$name: untracked file: $entry" ;;
    esac
  done < <(cd "$dir" && find . -type f)

  while IFS= read -r entry; do
    entry=${entry#"$component"/}
    case ${entry,,} in
      tests/* | readme.md | .gitignore) ;;
      config.json | */config.json | saved_animation.json | */saved_animation.json | logs/* | */logs/*) ;;
      *) [[ -f $dir/$entry ]] || fail "$name: tracked file is missing: $entry" ;;
    esac
  done < <(git -C "$repo" ls-files -- "$component")
}

check_archive led-client Client main.py
check_archive led-server Server app.py web/index.html

grep -Eq '"allowed_origins": *\[ *\]' "$work/led-server/config_structure.json" ||
  fail "the shipped server config allows a web origin"

web=$work/led-server/web
! grep -rEq 'https?://localhost|baseUrl:["'\''`]https?:' "$web" || fail "bundle has an absolute API base URL"
grep -rEq '/led/' "$web/assets" || fail "bundle has no API paths"

echo "PASS"
