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
if [[ $1 == -c ]]; then
  [[ -z ${FAKE_PYTHON_OLD:-} ]]
  exit
fi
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
    [[ $part != "${FAKE_START_FAIL:-}" ]] || exit 1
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

echo "an old python changes nothing"
if FAKE_PYTHON_OLD=1 installer client --no-service; then fail "old python was accepted"; fi
grep -q "Python 3.11 or newer" "$work/log" || fail "wrong error for an old python"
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
  [[ \${MV_MODE:-kill} == fail ]] || kill -9 \$PPID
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

save_state() {
  rm -rf "$work/saved"
  mkdir "$work/saved"
  cp -r "$LED_ROOT" "$LED_UNIT_DIR" "$FAKE_STATE" "$work/saved/"
}

load_state() {
  rm -rf "$LED_ROOT" "$LED_UNIT_DIR" "$FAKE_STATE"
  cp -r "$work/saved/root" "$work/saved/units" "$work/saved/state" "$work/"
  cp "$repo/deploy/install.sh" "$LED_BIN_DIR/led-update"
}

# Runs led-update with the Nth mv killing the script or failing. Returns 1 when there is no Nth mv.
interrupt() {
  local mode=$1 at=$2
  shift 2
  load_state
  echo 0 >"$work/moves"
  { MV_MODE=$mode KILL_AT=$at PATH=$work/stubs:$PATH update "$@" || true; } 2>/dev/null
  (($(cat "$work/moves") >= at)) || return 1
  cp "$repo/deploy/install.sh" "$LED_BIN_DIR/led-update"
  update --recover || fail "recovery after $mode at move $at"
}

assert_whole_with_fallback() {
  local fallback=$1 current=$2 where=$3
  if [[ $(cat "$client/VERSION") == "$current" ]]; then
    assert_version "$client" "$current"
    assert_version "$client/.previous" "$fallback"
  else
    echo "$where: $(cat "$client/VERSION")" >>"$work/log"
    assert_version "$client" "$fallback"
  fi
  [[ ! -e $client/.restore ]] || fail "$where: .restore left behind"
}

fresh() {
  rm -rf "$LED_ROOT" "$LED_BIN_DIR" "$LED_UNIT_DIR" "$FAKE_STATE"
  mkdir -p "$LED_UNIT_DIR" "$FAKE_STATE"
  latest v1.0.0
}

echo "power loss or a failed mv during --rollback keeps the previous version"
fresh
installer client || fail "install"
update --version v2.0.0 || fail "update"
echo active >"$FAKE_STATE/client"
save_state
for mode in kill fail; do
  at=1
  while interrupt "$mode" "$at" --rollback; do
    assert_whole_with_fallback v1.0.0 v2.0.0 "$mode at $at"
    if [[ $(cat "$client/VERSION") == v2.0.0 ]]; then
      update --rollback || fail "rollback after $mode at move $at"
      assert_version "$client" v1.0.0
    fi
    assert_clean
    at=$((at + 1))
  done
  ((at > 8)) || fail "only $at interruption points"
done

echo "power loss or a failed mv during an automatic rollback keeps the previous version"
fresh
latest v2.0.0
installer client || fail "install"
echo active >"$FAKE_STATE/client"
save_state
for mode in kill fail; do
  at=1
  while interrupt "$mode" "$at" --version v3.0.0-bad; do
    assert_whole_with_fallback v2.0.0 v3.0.0-bad "auto $mode at $at"
    at=$((at + 1))
  done
  ((at > 15)) || fail "only $at interruption points"
done

echo "--recover waits for the lock and looks again"
mkdir "$work/lockstubs"
cat >"$work/lockstubs/flock" <<'FAKE'
#!/usr/bin/env bash
echo "$*" >>"$FAKE_STATE/flock"
# Stands for the other run finishing while this one waits.
if [[ -n ${FAKE_FINISH:-} ]]; then rm -f "$FAKE_FINISH"; fi
FAKE
chmod +x "$work/lockstubs/flock"
fresh
installer client || fail "install"
: >"$client/.swap-in"
FAKE_FINISH=$client/.swap-in PATH=$work/lockstubs:$PATH update --recover || fail "recover"
grep -qx -- "-w 60 9" "$FAKE_STATE/flock" || fail "--recover does not wait for the lock"
! grep -q interrupted "$work/log" || fail "--recover did not look again"
assert_version "$client" v1.0.0
PATH=$work/lockstubs:$PATH update || fail "update"
grep -qx -- "-n 9" "$FAKE_STATE/flock" || fail "update must not wait for the lock"

echo "leftover trash is removed"
mkdir "$client/.new.trash" "$client/.previous.trash"
update || fail "update"
[[ ! -e $client/.new.trash && ! -e $client/.previous.trash ]] || fail "trash not swept"

echo "the service user is created before the service stops"
mkdir "$work/userstubs"
cat >"$work/userstubs/id" <<'FAKE'
#!/usr/bin/env bash
[[ -n ${FAKE_USER_GROUPS:-} ]] || exit 1
echo "$FAKE_USER_GROUPS"
FAKE
cat >"$work/userstubs/getent" <<'FAKE'
#!/usr/bin/env bash
[[ -n ${FAKE_GROUP:-} ]]
FAKE
cat >"$work/userstubs/useradd" <<'FAKE'
#!/usr/bin/env bash
echo "useradd $*" >>"$FAKE_STATE/calls"
[[ -z ${FAKE_USERADD_FAIL:-} ]]
FAKE
cat >"$work/userstubs/chown" <<'FAKE'
#!/usr/bin/env bash
echo "chown $*" >>"$FAKE_STATE/calls"
[[ -z ${FAKE_CHOWN_FAIL:-} ]]
FAKE
chmod +x "$work/userstubs/"*
fresh
installer server || fail "install"
echo active >"$FAKE_STATE/server"
latest v2.0.0
: >"$FAKE_STATE/calls"
if FAKE_USERADD_FAIL=1 LED_SKIP_USER=0 PATH=$work/userstubs:$PATH update; then fail "useradd failure ignored"; fi
! grep -q "^stop " "$FAKE_STATE/calls" || fail "service stopped before the user existed"
assert_version "$server" v1.0.0
: >"$FAKE_STATE/calls"
FAKE_GROUP=1 LED_SKIP_USER=0 PATH=$work/userstubs:$PATH update || fail "update with an existing group"
grep -q "^useradd .*--gid led .*led$" "$FAKE_STATE/calls" || fail "existing group not used"
[[ $(grep -n -m1 "^useradd" "$FAKE_STATE/calls" | cut -d: -f1) -lt \
  $(grep -n -m1 "^stop" "$FAKE_STATE/calls" | cut -d: -f1) ]] || fail "useradd after the stop"
grep -qx "chown root:led $server/config.json" "$FAKE_STATE/calls" || fail "config.json not owned by root:led"

# Git Bash on NTFS ignores chmod.
touch "$work/probe"
chmod 640 "$work/probe"
modes_work=0
[[ $(stat -c %a "$work/probe") != 640 ]] || modes_work=1

assert_mode() {
  ((!modes_work)) || [[ $(stat -c %a "$server/config.json") == "$1" ]] || fail "$2"
}

echo "the server config is closed to other users"
((modes_work)) || echo "  (no file modes here: mode checks skipped)"
fresh
installer server --no-service || fail "install without services"
assert_mode 644 "--no-service changed the mode of config.json"
installer server || fail "install"
assert_mode 640 "config.json of a current version is not 640"
echo mine >"$server/config.json"
chmod 644 "$server/config.json"
update --version v2.0.0 || fail "update"
assert_mode 640 "config.json is not 640 after an update"
[[ $(cat "$server/config.json") == mine ]] || fail "config.json changed"
chmod 644 "$server/config.json"
update --version v1.0.0 --no-service || fail "update without services"
assert_mode 644 "--no-service changed the mode of config.json"
fresh
installer server || fail "first install with services"
assert_mode 640 "new config.json is not 640"

# Runs the installer with a service user that is in the given groups.
as_user() {
  local groups=$1
  shift
  FAKE_USER_GROUPS=$groups FAKE_GROUP=1 LED_SKIP_USER=0 PATH=$work/userstubs:$PATH "$@"
}

assert_refused() {
  : >"$FAKE_STATE/calls"
  if "${@:2}"; then fail "$1 was accepted"; fi
  assert_version "$server" v2.0.0
  ! grep -q "^stop " "$FAKE_STATE/calls" || fail "$1: service stopped"
}

echo "--recover protects the config and never fails"
fresh
installer server || fail "install"
chmod 644 "$server/config.json"
: >"$FAKE_STATE/calls"
update --recover --no-service || fail "recover without services"
assert_mode 644 "--recover --no-service changed the mode"
as_user "" update --recover || fail "recover without a service user"
assert_mode 644 "--recover without a service user changed the mode"
as_user users update --recover || fail "recover with a user outside the group"
assert_mode 644 "--recover closed the config to the service user"
! grep -q "^chown " "$FAKE_STATE/calls" || fail "owner changed without a usable service user"
FAKE_CHOWN_FAIL=1 as_user led update --recover || fail "a failed chown stops the service start"
grep -q "warning:" "$work/log" || fail "no warning for a failed chown"
assert_mode 644 "mode changed after a failed chown"
: >"$FAKE_STATE/calls"
as_user "users led" update --recover || fail "recover"
grep -qx "chown root:led $server/config.json" "$FAKE_STATE/calls" || fail "--recover does not set the owner"
assert_mode 640 "--recover does not set the mode"
chmod 644 "$server/config.json"
: >"$FAKE_STATE/calls"
update --recover || fail "recover with LED_SKIP_USER"
! grep -q "^chown " "$FAKE_STATE/calls" || fail "LED_SKIP_USER ignored"
assert_mode 640 "--recover with LED_SKIP_USER does not set the mode"

echo "a config or user that cannot work stops the run before it changes anything"
fresh
installer server || fail "install"
update --version v2.0.0 || fail "update"
echo active >"$FAKE_STATE/server"
assert_refused "an update with a user outside the group" as_user users update --version v1.0.0
grep -q "not in group led" "$work/log" || fail "wrong error for a user outside the group"
assert_refused "a rollback with a user outside the group" as_user users update --rollback
mv "$server/config.json" "$work/elsewhere.json"
ln -s "$work/elsewhere.json" "$server/config.json" 2>/dev/null || true
if [[ -L $server/config.json ]]; then
  assert_refused "an update with a symlinked config.json" update --version v1.0.0
  grep -q "config.json is a symlink" "$work/log" || fail "wrong error for a symlinked config.json"
  assert_refused "a rollback with a symlinked config.json" update --rollback
  update --recover || fail "a symlinked config.json stops the service start"
  grep -q "warning:.*symlink" "$work/log" || fail "no warning for a symlinked config.json"
else
  echo "  (no symlinks here: symlink check skipped)"
fi

echo "--rollback restores only what the last update changed"
fresh
installer client || fail "install client"
update --version v2.0.0 || fail "update client"
installer server || fail "install server"
update --version v2.0.0 || fail "update server"
update --rollback || fail "rollback"
assert_version "$server" v1.0.0
assert_version "$client" v2.0.0
if update --rollback; then fail "second rollback did something"; fi
assert_version "$client" v2.0.0

echo "a failed start during --rollback still restores the other part"
fresh
installer client || fail "install client"
installer server || fail "install server"
update --version v2.0.0 || fail "update"
echo active >"$FAKE_STATE/client"
echo active >"$FAKE_STATE/server"
if FAKE_START_FAIL=client update --rollback; then fail "failed start not reported"; fi
grep -q "journalctl -u led-client.service" "$work/log" || fail "no journalctl hint"
assert_version "$client" v1.0.0
assert_version "$server" v1.0.0
[[ $(cat "$FAKE_STATE/server") == active ]] || fail "server not restarted"

echo "PASS"
