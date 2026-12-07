#!/usr/bin/env bash
# Runs install.sh against file:// releases in a temp directory. systemd, users and pip are fakes.
set -euo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

url_path=$work
if command -v cygpath >/dev/null 2>&1; then url_path=/$(cygpath -m "$work"); fi

export LED_ROOT=$work/root
export LED_RELEASE_BASE=file://$url_path/releases
export LED_BIN_DIR=$work/bin
export LED_UNIT_DIR=$work/units
export LED_SYSTEMCTL=$work/systemctl
export LED_PYTHON=$work/python
export LED_SKIP_USER=1
export LED_HEALTH_SECONDS=1
export FAKE_STATE=$work/state

client=$LED_ROOT/client
server=$LED_ROOT/server

fail() {
  echo "FAIL: $1" >&2
  [[ ! -f $work/log ]] || cat "$work/log" >&2
  exit 1
}

cat >"$LED_PYTHON" <<'FAKE'
#!/usr/bin/env bash
[[ $1 == -m && $2 == venv ]] || exit 1
mkdir -p "$3/bin"
cat >"$3/bin/python" <<'PY'
#!/usr/bin/env bash
[[ ${1:-} != -m || -z ${FAKE_PIP_FAIL:-} ]]
PY
printf '#!%s/bin/python\n' "$3" >"$3/bin/pip"
chmod +x "$3/bin/python" "$3/bin/pip"
FAKE

# A release whose VERSION ends in -bad never stays up.
cat >"$LED_SYSTEMCTL" <<'FAKE'
#!/usr/bin/env bash
mkdir -p "$FAKE_STATE"
echo "$*" >>"$FAKE_STATE/calls"
part=${2:-}
part=${part#led-}
part=${part%.service}
case $1 in
  is-active) cat "$FAKE_STATE/$part" 2>/dev/null || echo inactive ;;
  stop)
    cp "$LED_UNIT_DIR/$2" "$FAKE_STATE/unit-at-stop" 2>/dev/null || true
    echo inactive >"$FAKE_STATE/$part"
    ;;
  start)
    case $(cat "$LED_ROOT/$part/VERSION" 2>/dev/null) in
      *-bad) echo failed >"$FAKE_STATE/$part" ;;
      *) echo active >"$FAKE_STATE/$part" ;;
    esac
    ;;
esac
FAKE
chmod +x "$LED_PYTHON" "$LED_SYSTEMCTL"

release() {
  local version=$1 part main out=$work/releases/download/$1 stage
  mkdir -p "$out"
  for part in client server; do
    [[ $part == client ]] && main=main.py || main=app.py
    stage=$work/stage/$part-$version
    mkdir -p "$stage/lib"
    echo "$version" >"$stage/VERSION"
    echo "$version" >"$stage/$main"
    echo "$version" >"$stage/lib/code"
    echo "$version" >"$stage/only-$version"
    echo "# $version" >"$stage/requirements.txt"
    echo '{"template": true}' >"$stage/config_structure.json"
    cp "$repo/deploy/led-$part.service" "$stage/"
    (cd "$stage" && tar -czf - -- *) >"$out/led-$part.tar.gz"
  done
  cp "$repo/deploy/install.sh" "$out/"
  echo "# from $version" >>"$out/install.sh"
  (cd "$out" && sha256sum led-client.tar.gz led-server.tar.gz install.sh >SHA256SUMS)
}

latest() {
  rm -rf "$work/releases/latest"
  mkdir -p "$work/releases/latest"
  cp -r "$work/releases/download/$1" "$work/releases/latest/download"
}

installer() { bash "$repo/deploy/install.sh" "$@" >"$work/log" 2>&1; }
update() { bash "$LED_BIN_DIR/led-update" "$@" >"$work/log" 2>&1; }

snapshot() {
  (cd "$work" && find root bin units -type f -exec sha256sum {} + 2>/dev/null | sort -k2) || true
}

assert_version() {
  local dir=$1 version=$2 main=main.py file
  [[ $dir != "$server" ]] || main=app.py
  for file in VERSION "$main" lib/code "only-$version"; do
    [[ -f $dir/$file && $(cat "$dir/$file") == "$version" ]] || fail "$dir/$file is not $version"
  done
  [[ $(cd "$dir" && echo only-*) == "only-$version" ]] || fail "$dir mixes versions"
  grep -qx "# $version" "$dir/requirements.txt" || fail "$dir/requirements.txt is not $version"
  [[ -x $dir/.venv/bin/python ]] || fail "$dir has no venv"
}

assert_clean() {
  local left
  left=$(find "$LED_ROOT" \( -name .new -o -name '.tmp.*' -o -name '.swap-*' -o -name '*.trash' \) -print)
  [[ -z $left ]] || fail "left behind: $left"
}

assert_user_files() {
  [[ $(cat "$client/config.json") == mine ]] || fail "config.json changed"
  [[ $(cat "$client/saved_animation.json") == state ]] || fail "saved_animation.json changed"
  [[ $(cat "$client/logs/info.log") == line ]] || fail "logs changed"
  [[ $(cat "$client/notes.txt") == note ]] || fail "a file of the user changed"
}

release v1.0.0
release v2.0.0
release v3.0.0-bad
latest v1.0.0

echo "failed first install changes nothing"
if FAKE_PIP_FAIL=1 installer client --no-service; then fail "pip failure was ignored"; fi
grep -q "build-essential python3-dev" "$work/log" || fail "no compiler hint"
[[ ! -e $LED_ROOT && ! -e $LED_BIN_DIR ]] || fail "failed install left files"

echo "fresh install"
installer client --no-service || fail "install"
assert_version "$client" v1.0.0
assert_clean
cmp -s "$client/config.json" "$client/config_structure.json" || fail "config.json is not the template"
[[ -x $LED_BIN_DIR/led-update ]] || fail "led-update is missing"
[[ $(head -n 1 "$client/.venv/bin/pip") == "#!$client/.venv/bin/python" ]] || fail "venv path not rewritten"
[[ ! -e $LED_UNIT_DIR && ! -e $FAKE_STATE ]] || fail "--no-service touched systemd"

echo mine >"$client/config.json"
echo state >"$client/saved_animation.json"
mkdir "$client/logs"
echo line >"$client/logs/info.log"
echo note >"$client/notes.txt"

echo "running twice is safe"
before=$(snapshot)
installer client --no-service || fail "second install"
[[ $(snapshot) == "$before" ]] || fail "second install changed files"

echo "bad checksum changes nothing"
latest v2.0.0
for asset in led-client.tar.gz install.sh; do
  latest v2.0.0
  echo broken >>"$work/releases/latest/download/$asset"
  if update --no-service; then fail "bad $asset was accepted"; fi
  grep -q "checksum mismatch" "$work/log" || fail "wrong error for bad $asset"
  [[ $(snapshot) == "$before" ]] || fail "bad $asset changed files"
done

echo "failed pip changes nothing"
latest v2.0.0
if FAKE_PIP_FAIL=1 update --no-service; then fail "pip failure was ignored"; fi
[[ $(snapshot) == "$before" ]] || fail "pip failure changed files"
assert_clean

echo "update keeps the user's files and updates led-update"
update --no-service || fail "update"
assert_version "$client" v2.0.0
assert_user_files
assert_clean
grep -qx "# from v2.0.0" "$LED_BIN_DIR/led-update" || fail "led-update did not update itself"

echo "rollback"
update --rollback --no-service || fail "rollback"
assert_version "$client" v1.0.0
assert_user_files
assert_clean
if update --rollback --no-service; then fail "second rollback did something"; fi
assert_version "$client" v1.0.0

echo "pinned version"
update --version 2.0.0 --no-service || fail "pinned update"
assert_version "$client" v2.0.0
update --version v1.0.0 --no-service || fail "pinned downgrade"
assert_version "$client" v1.0.0

echo "power loss at every move leaves one whole version"
cp -r "$LED_ROOT" "$work/saved-root"
mkdir "$work/stubs"
real_mv=$(command -v mv)
cat >"$work/stubs/mv" <<FAKE
#!/usr/bin/env bash
n=\$((\$(cat "$work/moves") + 1))
echo \$n >"$work/moves"
if [[ \$n == "\$KILL_AT" ]]; then
  kill -9 \$PPID
  exit 1
fi
exec "$real_mv" "\$@"
FAKE
chmod +x "$work/stubs/mv"
kill_at=1
while :; do
  rm -rf "$LED_ROOT"
  cp -r "$work/saved-root" "$LED_ROOT"
  echo 0 >"$work/moves"
  # The braces swallow the shell's "Killed" notices.
  if { KILL_AT=$kill_at PATH=$work/stubs:$PATH update --version v2.0.0 --no-service; } 2>/dev/null; then break; fi
  cp "$repo/deploy/install.sh" "$LED_BIN_DIR/led-update"
  update --recover || fail "recovery after move $kill_at"
  if [[ $(cat "$client/VERSION") == v2.0.0 ]]; then
    assert_version "$client" v2.0.0
  else
    assert_version "$client" v1.0.0
  fi
  assert_user_files
  update --version v2.0.0 --no-service || fail "update after a loss at move $kill_at"
  assert_version "$client" v2.0.0
  assert_clean
  kill_at=$((kill_at + 1))
done
((kill_at > 10)) || fail "only $kill_at interruption points"

echo "an old cloned install is stopped before its unit is replaced"
rm -rf "$LED_ROOT" "$LED_BIN_DIR"
mkdir -p "$LED_UNIT_DIR" "$FAKE_STATE"
echo "WorkingDirectory=/opt/LED-Controller-Websocket/Client" >"$LED_UNIT_DIR/led-client.service"
echo active >"$FAKE_STATE/client"
latest v1.0.0
installer client || fail "install over a clone"
grep -q LED-Controller-Websocket "$FAKE_STATE/unit-at-stop" || fail "unit replaced before the stop"
grep -qx "WorkingDirectory=$client" "$LED_UNIT_DIR/led-client.service" || fail "unit not replaced"
grep -qx "ExecStartPre=+$LED_BIN_DIR/led-update --recover" "$LED_UNIT_DIR/led-client.service" ||
  fail "unit has no recovery step"
grep -qx "enable led-client.service" "$FAKE_STATE/calls" || fail "service not enabled"
! grep -q "^start " "$FAKE_STATE/calls" || fail "first install started the service"
[[ $(cat "$FAKE_STATE/client") == inactive ]] || fail "old client still runs"

echo "update restarts a running service"
installer server || fail "server install"
[[ -d $server/logs ]] || fail "server has no logs directory"
echo active >"$FAKE_STATE/client"
latest v2.0.0
update || fail "update with services"
assert_version "$client" v2.0.0
assert_version "$server" v2.0.0
[[ $(cat "$FAKE_STATE/client") == active ]] || fail "running service not restarted"
[[ $("$LED_SYSTEMCTL" is-active led-server.service) == inactive ]] || fail "stopped service was started"

echo "a service that does not stay up is rolled back"
latest v3.0.0-bad
if update; then fail "bad release was accepted"; fi
assert_version "$client" v2.0.0
[[ $(cat "$FAKE_STATE/client") == active ]] || fail "service not running after rollback"
assert_clean

echo "PASS"
