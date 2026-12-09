#!/usr/bin/env bash
set -euo pipefail

usage="usage: build-release.sh <version> <out-dir>"
version=${1:?$usage}
out=${2:?$usage}

if [[ ! $version =~ ^v?[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]]; then
  echo "invalid version: $version" >&2
  exit 1
fi

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
mkdir -p "$out"
out=$(cd "$out" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

copy_tracked() {
  local component=$1 dest=$2 file
  git -C "$repo" ls-files -z -- "$component" \
    ":(exclude)$component/tests" \
    ":(exclude,icase)$component/readme.md" \
    ":(exclude)$component/.gitignore"     ":(exclude,glob)$component/**/config.json"     ":(exclude,glob)$component/**/saved_animation.json"     ":(exclude,glob)$component/**/logs/**" >"$work/files"
  while IFS= read -r -d '' file; do
    mkdir -p "$dest/$(dirname "${file#"$component"/}")"
    cp "$repo/$file" "$dest/${file#"$component"/}"
  done <"$work/files"
}

build_web() {
  local gui=$work/gui
  copy_tracked GUI "$gui"
  printf '{"server":{"baseUrl":"","port":0}}\n' >"$gui/config.json"
  bash "$repo/deploy/stamp-version.sh" "$version" "$gui/package.json"
  (cd "$gui" && npm ci && npm run build)
  # An absolute API base would pin every installation to the build machine's server.
  if grep -rEq 'baseUrl:["'\''`]https?:' "$gui/dist"; then
    echo "the built GUI has an absolute API base URL" >&2
    exit 1
  fi
}

pack() {
  local name=$1 stage=$2
  printf '%s\n' "$version" >"$stage/VERSION"
  cp "$repo/deploy/$name.service" "$stage/"
  # Writing to stdout keeps GNU tar from reading a "C:" path as a remote host.
  (cd "$stage" && tar --owner=0 --group=0 --numeric-owner --mode=u=rwX,go=rX -czf - -- *) >"$out/$name.tar.gz"
}

copy_tracked Client "$work/client"
pack led-client "$work/client"

build_web
copy_tracked Server "$work/server"
cp -r "$work/gui/dist" "$work/server/web"
pack led-server "$work/server"

cp "$repo/deploy/install.sh" "$out/"
(cd "$out" && sha256sum led-client.tar.gz led-server.tar.gz install.sh | sed 's/ \*/  /' >SHA256SUMS)
