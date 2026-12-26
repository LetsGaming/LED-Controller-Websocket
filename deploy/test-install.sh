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
export LED_TTY=/dev/null
export LED_APT=$work/apt
export LED_BOOT_CONFIG=$work/boot/config.txt
export LED_MODPROBE_DIR=$work/modprobe
export LED_REBOOT=$work/reboot
export LED_PROC_MODULES=$work/missing-modules
export LED_JOURNALCTL=$work/journalctl

client=$LED_ROOT/client
server=$LED_ROOT/server

fail() {
  echo "FAIL: $1" >&2
  [[ ! -f $work/log ]] || cat "$work/log" >&2
  exit 1
}

cat >"$LED_PYTHON" <<'FAKE'
#!/usr/bin/env bash
[[ $1 == -I ]] || exit 3
shift
if [[ $1 == -c ]]; then
  [[ -z ${FAKE_PYTHON_OLD:-} ]]
  exit
fi
[[ $1 == -m && $2 == venv ]] || exit 1
mkdir -p "$3/bin"
[[ -z ${FAKE_NO_VENV_FILE:-} || ! -e $FAKE_NO_VENV_FILE ]] || exit 1
cat >"$3/bin/python" <<'PY'
#!/usr/bin/env bash
[[ ${1:-} == -I ]] || exit 3
shift
[[ ${1:-} != -c || -z ${FAKE_VENV_BROKEN:-} ]] || exit 1
[[ ${1:-} != -m ]] || [[ -z ${FAKE_PIP_FAIL:-} && ! -e ${FAKE_PIP_NEED:-/nonexistent} ]]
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
cat >"$LED_APT" <<'FAKE'
#!/usr/bin/env bash
mkdir -p "$FAKE_STATE"
echo "${DEBIAN_FRONTEND:-unset} $*" >>"$FAKE_STATE/apt"
if [[ " $* " == *" install "* ]]; then
  [[ -z ${FAKE_APT_FAIL:-} ]] || exit 100
  for arg in "$@"; do
    case $arg in
      python3-venv) [[ -z ${FAKE_NO_VENV_FILE:-} ]] || rm -f "$FAKE_NO_VENV_FILE" ;;
      build-essential) [[ -z ${FAKE_PIP_NEED:-} ]] || rm -f "$FAKE_PIP_NEED" ;;
    esac
  done
fi
exit 0
FAKE
cat >"$LED_REBOOT" <<'FAKE'
#!/usr/bin/env bash
mkdir -p "$FAKE_STATE"
echo reboot >>"$FAKE_STATE/reboot"
FAKE
cat >"$LED_JOURNALCTL" <<'FAKE'
#!/usr/bin/env bash
echo "journal line: $*"
FAKE
chmod +x "$LED_PYTHON" "$LED_SYSTEMCTL" "$LED_APT" "$LED_REBOOT" "$LED_JOURNALCTL"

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
    echo '{"strip": {"LED_COUNT": 300, "LED_PIN": 18}, "websocket": {"server_address": "192.168.2.10", "server_port": "8888"}, "sunset_provider": {"disable_provider": false}, "other": {"keep": 1}}' >"$stage/config_structure.json"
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
  left=$(find "$LED_ROOT" \( -name .new -o -name '.tmp.*' -o -name '.swap-*' -o -name '*.trash' -o -name '.health-pending-*' \) -print)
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

echo "a venv that lost its packages is built again"
FAKE_VENV_BROKEN=1 installer client --no-service || fail "install over a broken venv"
grep -q "client: preparing v1.0.0" "$work/log" || fail "a broken venv counted as current"
assert_version "$client" v1.0.0
assert_user_files
assert_clean
before=$(snapshot)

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

echo "an update that ended before its check is checked by the next run"
mkdir -p "$work/hangup"
cat >"$work/hangup/sleep" <<'FAKE'
#!/usr/bin/env bash
# The terminal closes during the check of the new version.
kill -HUP "$PPID"
FAKE
chmod +x "$work/hangup/sleep"
if PATH=$work/hangup:$PATH update; then fail "an interrupted update succeeded"; fi
assert_version "$client" v3.0.0-bad
[[ -e $LED_ROOT/.health-pending-client ]] || fail "no mark that the check is still open"
if update; then fail "an unchecked bad release was accepted"; fi
grep -q "ended before its check" "$work/log" || fail "the open check was not announced"
assert_version "$client" v2.0.0
[[ $(cat "$FAKE_STATE/client") == active ]] || fail "service not running after the late rollback"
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

echo "client options: bad values stop the run before anything changes"
bad_option() {
  local expect=$1
  shift
  if installer "$@"; then fail "accepted: $*"; fi
  grep -q -- "$expect" "$work/log" || fail "wrong error for: $*"
  [[ ! -e $LED_ROOT && ! -e $LED_BIN_DIR && ! -e $LED_UNIT_DIR ]] || fail "changed files for: $*"
}
fresh
rm -rf "$LED_ROOT" "$LED_BIN_DIR" "$LED_UNIT_DIR" "$FAKE_STATE"
long_name=$(printf 'x%.0s' $(seq 129))
bad_option "server address" client --server ""
bad_option "server address" client --server "a b"
bad_option "server address" client --server "a/b"
bad_option "server-port" client --server-port 0
bad_option "server-port" client --server-port 70000
bad_option "server-port" client --server-port abc
bad_option "leds" client --leds 0
bad_option "leds" client --leds many
bad_option "pin" client --pin x
bad_option "name" client --name ""
bad_option "name" client --name "$long_name"
bad_option "name" client --name $'a\nb'
bad_option "needs a value" client --server
bad_option "needs a value" client --name --leds
bad_option "server address" client --server -x
bad_option "server address" client --server ::1
bad_option "server address" client --server a:b
bad_option "unknown argument" client --bogus
bad_option "only work with" server --leds 5
bad_option "only work with" --leds 5
bad_option "only work with" client --rollback --leds 5
bad_option "needs the service" client --name x --no-service

echo "client options: every value lands in config.json and the name in a drop-in"
if command -v python3 >/dev/null 2>&1 && python3 -c 'import json' >/dev/null 2>&1; then
  export LED_CONFIG_PYTHON=python3
else
  export LED_CONFIG_PYTHON=python
fi
json_get() {
  "$LED_CONFIG_PYTHON" -c 'import json, sys
node = json.load(open(sys.argv[1]))
for key in sys.argv[2].split("."):
    node = node[key]
print(json.dumps(node))' "$1" "$2"
}
assert_json() {
  [[ $(json_get "$client/config.json" "$1") == "$2" ]] || fail "$1 is $(json_get "$client/config.json" "$1"), not $2"
}
dropin=$LED_UNIT_DIR/led-client.service.d/10-name.conf
fresh
# shellcheck disable=SC2016 # literal $a, not a variable
strip_name='living room "x" $a %b \c'
installer client --server 10.0.0.7 --server-port 9000 --leds 150 --pin 12 --name "$strip_name" --no-schedule --no-system --reboot ||
  fail "install with options"
assert_json websocket.server_address '"10.0.0.7"'
assert_json websocket.server_port '"9000"'
assert_json strip.LED_COUNT 150
assert_json strip.LED_PIN 12
assert_json sunset_provider.disable_provider true
assert_json other.keep 1
[[ $(sed -n 1p "$dropin") == '[Service]' ]] || fail "wrong drop-in header"
! grep -q ExecStart "$dropin" || fail "the drop-in copies ExecStart"
# shellcheck disable=SC2016 # literal $a, not a variable
grep -Fxq 'Environment="LED_NAME=living room \"x\" $a %%b \\c"' "$dropin" ||
  fail "wrong name in the drop-in: $(cat "$dropin")"
grep -qx "daemon-reload" "$FAKE_STATE/calls" || fail "no daemon-reload"

echo "client options: a re-run updates the config and keeps owner, mode and other keys"
((modes_work)) || echo "  (no file modes here: mode checks skipped)"
"$LED_CONFIG_PYTHON" -c 'import json, sys
path = sys.argv[1]
data = json.load(open(path))
data["extra"] = {"mine": "yes"}
json.dump(data, open(path, "w"))' "$client/config.json"
chmod 640 "$client/config.json"
owner_before=$(stat -c %u:%g "$client/config.json")
installer client --leds 200 || fail "re-run with options"
assert_json strip.LED_COUNT 200
assert_json websocket.server_address '"10.0.0.7"'
assert_json extra.mine '"yes"'
assert_json sunset_provider.disable_provider true
[[ $(stat -c %u:%g "$client/config.json") == "$owner_before" ]] || fail "owner changed"
((!modes_work)) || [[ $(stat -c %a "$client/config.json") == 640 ]] || fail "mode changed"
grep -Fq 'LED_NAME=living room' "$dropin" || fail "re-run lost the name"
[[ -z $(find "$client" -maxdepth 1 -name '.config.json.*') ]] || fail "temp file left behind"
installer client --name plain || fail "re-run with a name"
grep -Fxq 'Environment="LED_NAME=plain"' "$dropin" || fail "name not replaced"

echo "client options: a bad value on a re-run changes nothing"
before=$(snapshot)
if installer client --leds 0; then fail "bad re-run accepted"; fi
[[ $(snapshot) == "$before" ]] || fail "bad re-run changed files"

echo "client options: questions on a first install only, for missing values only, through LED_TTY"
printf '10.1.1.1\n50\nmy strip\n' >"$work/tty"
fresh
LED_TTY=$work/tty installer client || fail "install with answers"
assert_json websocket.server_address '"10.1.1.1"'
assert_json strip.LED_COUNT 50
grep -Fxq 'Environment="LED_NAME=my strip"' "$dropin" || fail "asked name not used"
printf '10.9.9.9\n99\nother\n' >"$work/tty"
LED_TTY=$work/tty installer client || fail "re-run"
assert_json websocket.server_address '"10.1.1.1"'
assert_json strip.LED_COUNT 50

fresh
printf '77\n' >"$work/tty"
LED_TTY=$work/tty installer client --server 1.2.3.4 --name given || fail "install with some options"
assert_json websocket.server_address '"1.2.3.4"'
assert_json strip.LED_COUNT 77
grep -Fxq 'Environment="LED_NAME=given"' "$dropin" || fail "given name not used"

echo "client options: answers are read from the tty when the script comes from a pipe"
fresh
printf 'bad host\n10.2.2.2\n\n\n' >"$work/tty"
LED_TTY=$work/tty bash -s -- client >"$work/log" 2>&1 <"$repo/deploy/install.sh" || fail "piped install"
assert_json websocket.server_address '"10.2.2.2"'
assert_json strip.LED_COUNT 300
[[ ! -e $dropin ]] || fail "an empty name made a drop-in"
grep -q "server address must be" "$work/log" || fail "no message for a bad answer"

echo "client options: an empty server answer is asked once more"
fresh
printf '\n10.3.3.3\n\n\n' >"$work/tty"
LED_TTY=$work/tty installer client || fail "install with a second try"
assert_json websocket.server_address '"10.3.3.3"'
grep -q "Enter it, or press Enter again" "$work/log" || fail "no second question"

echo "client options: --no-service does not ask for a name"
fresh
printf '10.4.4.4\n\nunasked\n' >"$work/tty"
LED_TTY=$work/tty installer client --no-service || fail "install without service"
assert_json websocket.server_address '"10.4.4.4"'
! grep -q "Name of this strip" "$work/log" || fail "asked for a name without the service"

echo "client options: a name may start with a dash, an IPv6 address needs brackets"
fresh
installer client --server '[::1]' --name -lamp || fail "install with a dash name"
assert_json websocket.server_address '"[::1]"'
grep -Fxq 'Environment="LED_NAME=-lamp"' "$dropin" || fail "dash name not written"

echo "client options: a hostile json.py in the current directory is not imported"
fresh
mkdir -p "$work/hostile"
echo 'open("pwned", "w").close()' >"$work/hostile/json.py"
(cd "$work/hostile" && installer client --leds 5) || fail "install from a hostile directory"
[[ ! -e $work/hostile/pwned ]] || fail "json.py of the current directory was imported"
assert_json strip.LED_COUNT 5

echo "client options: a config edit that fails changes nothing"
printf '#!/usr/bin/env bash\nexit 1\n' >"$work/badpy"
chmod +x "$work/badpy"
fresh
rm -rf "$LED_ROOT" "$LED_BIN_DIR" "$LED_UNIT_DIR" "$FAKE_STATE"
if LED_CONFIG_PYTHON=$work/badpy installer client --leds 5; then fail "failed edit accepted on a first install"; fi
grep -q "Nothing changed" "$work/log" || fail "no message for a failed edit"
[[ ! -e $LED_ROOT && ! -e $LED_BIN_DIR && ! -e $LED_UNIT_DIR ]] || fail "failed edit left files"
fresh
installer client || fail "install"
latest v2.0.0
before=$(snapshot)
if LED_CONFIG_PYTHON=$work/badpy installer client --leds 5; then fail "failed edit accepted on an update"; fi
[[ $(snapshot) == "$before" ]] || fail "failed edit changed files on an update"
assert_version "$client" v1.0.0
assert_clean
latest v1.0.0

echo "client options: a running service is told to restart, and leftovers are swept"
fresh
installer client --server 10.5.5.5 || fail "install"
touch "$client/.config.json.leftover"
echo active >"$FAKE_STATE/client"
installer client || fail "re-run without options"
! grep -q "restart:" "$work/log" || fail "restart hint without options"
[[ ! -e $client/.config.json.leftover ]] || fail "leftover not swept"
installer client --leds 20 || fail "re-run with options"
grep -q "restart: sudo systemctl restart led-client" "$work/log" || fail "no restart hint"
! grep -q "the service runs" "$work/log" || fail "two messages about the running service"
! grep -q "^restart " "$FAKE_STATE/calls" || fail "the installer restarted the service"

echo "client options: no readable tty keeps the template and warns"
fresh
LED_TTY=$work/missing installer client || fail "install without a tty"
assert_json websocket.server_address '"192.168.2.10"'
grep -q "WARNING: no server address" "$work/log" || fail "no warning without a server address"
fresh
LED_TTY=$work/missing installer client --server 1.1.1.1 || fail "install with a server"
! grep -q WARNING "$work/log" || fail "warning although a server was given"

reset_boot() {
  rm -rf "${work:?}/boot" "${LED_MODPROBE_DIR:?}"
  mkdir -p "$work/boot"
  if (($#)); then printf '%s\n' "$@" >"$LED_BOOT_CONFIG"; fi
}
count_lines() { grep -c -- "$1" "$2" || true; }
backup=$LED_BOOT_CONFIG.led-backup
blacklist=$LED_MODPROBE_DIR/snd-blacklist.conf
no_leftovers() {
  [[ -z $(find "$work/boot" -mindepth 1 ! -name config.txt ! -name config.txt.led-backup) ]] ||
    fail "temp files left in the boot directory"
}

echo "system: venv support comes from apt only when it is missing"
reset_boot
fresh
installer client --server 10.6.6.6 || fail "install"
[[ ! -e $FAKE_STATE/apt ]] || fail "apt was used although nothing was missing"
fresh
: >"$work/no-venv"
FAKE_NO_VENV_FILE=$work/no-venv installer client --server 10.6.6.6 || fail "install without venv support"
grep -qx "noninteractive -o DPkg::Lock::Timeout=120 install -y --no-install-recommends python3-venv" "$FAKE_STATE/apt" ||
  fail "python3-venv not installed through apt"
assert_version "$client" v1.0.0
fresh
rm -rf "$LED_ROOT"
: >"$work/no-venv"
if FAKE_NO_VENV_FILE=$work/no-venv installer client --no-system; then fail "--no-system installed apt packages"; fi
grep -q "python3-venv" "$work/log" || fail "no venv hint"
[[ ! -e $FAKE_STATE/apt && ! -e $LED_ROOT ]] || fail "--no-system touched apt or the install root"
if FAKE_APT_FAIL=1 FAKE_NO_VENV_FILE=$work/no-venv installer client; then fail "failed apt accepted"; fi
grep -q "python3-venv" "$work/log" || fail "no venv hint after a failed apt"
[[ ! -e $LED_ROOT ]] || fail "failed apt left files"

echo "system: a pip failure installs the compiler packages and tries once more"
fresh
: >"$work/need-cc"
FAKE_PIP_NEED=$work/need-cc installer client --server 10.6.6.6 || fail "install with a compiler install"
grep -qx "noninteractive -o DPkg::Lock::Timeout=120 install -y --no-install-recommends build-essential python3-dev" "$FAKE_STATE/apt" ||
  fail "build-essential not installed"
assert_version "$client" v1.0.0
fresh
rm -rf "$LED_ROOT"
if FAKE_PIP_FAIL=1 installer client; then fail "a second pip failure was ignored"; fi
[[ $(count_lines "^noninteractive -o DPkg::Lock::Timeout=120 install" "$FAKE_STATE/apt") == 1 ]] || fail "apt install did not run exactly once"
grep -q "pip failed. Nothing changed" "$work/log" || fail "wrong error after the retry"
grep -q "build-essential python3-dev" "$work/log" || fail "no compiler hint"
[[ ! -e $LED_ROOT ]] || fail "failed install left files"

echo "system: the audio setting is replaced, backed up once and written once"
reset_boot '# comment' 'dtparam=audio=on' 'gpu_mem=16'
fresh
installer client --server 10.6.6.6 || fail "install"
[[ $(cat "$LED_BOOT_CONFIG") == $'# comment\ndtparam=audio=off\ngpu_mem=16' ]] || fail "audio line not replaced: $(cat "$LED_BOOT_CONFIG")"
[[ $(cat "$backup") == $'# comment\ndtparam=audio=on\ngpu_mem=16' ]] || fail "backup is not the original"
[[ $(cat "$blacklist") == "blacklist snd_bcm2835" ]] || fail "modprobe file missing"
no_leftovers
[[ ! -e $FAKE_STATE/reboot ]] || fail "rebooted without --reboot"
! grep -q "^start " "$FAKE_STATE/calls" || fail "started although a reboot is needed"
grep -qx "enable led-client.service" "$FAKE_STATE/calls" || fail "service not enabled"
grep -q "reboot now: sudo reboot" "$work/log" || fail "no reboot line"
grep -q "not tested on hardware" "$work/log" || fail "no hardware note"
echo sentinel >"$backup"
before=$(cat "$LED_BOOT_CONFIG" "$blacklist")
installer client --server 10.6.6.6 || fail "second run"
[[ $(cat "$LED_BOOT_CONFIG" "$blacklist") == "$before" ]] || fail "second run changed the boot files"
[[ $(cat "$backup") == sentinel ]] || fail "backup was overwritten"
grep -q "no change" "$work/log" || fail "second run did not report no change"
[[ $(cat "$FAKE_STATE/client") == active ]] || fail "no change and a server: the service was not started"

echo "system: a loaded audio module keeps the reboot needed"
fresh
echo "snd_bcm2835 49152 0 - Live 0x0000000000000000" >"$work/modules"
LED_PROC_MODULES=$work/modules installer client --server 10.6.6.6 --reboot || fail "install with a loaded module"
[[ $(count_lines reboot "$FAKE_STATE/reboot") == 1 ]] || fail "no reboot for a loaded audio module"
! grep -q "^start " "$FAKE_STATE/calls" || fail "started with the audio module loaded"
: >"$work/modules"
installer client --server 10.6.6.6 || fail "install after the reboot"
[[ $(cat "$FAKE_STATE/client") == active ]] || fail "not started after the module is gone"

echo "system: an absent audio line is appended once"
reset_boot 'gpu_mem=16'
fresh
installer client --server 10.6.6.6 || fail "install"
[[ $(cat "$LED_BOOT_CONFIG") == $'gpu_mem=16\ndtparam=audio=off' ]] || fail "line not appended: $(cat "$LED_BOOT_CONFIG")"
reset_boot 'gpu_mem=16' '[cm4]' 'otg_mode=1'
fresh
installer client --server 10.6.6.6 || fail "install"
[[ $(cat "$LED_BOOT_CONFIG") == $'gpu_mem=16\n[cm4]\notg_mode=1\n[all]\ndtparam=audio=off' ]] ||
  fail "line not added under [all]: $(cat "$LED_BOOT_CONFIG")"
reset_boot
printf 'gpu_mem=16' >"$LED_BOOT_CONFIG"
fresh
installer client --server 10.6.6.6 || fail "install"
[[ $(cat "$LED_BOOT_CONFIG") == $'gpu_mem=16\ndtparam=audio=off' ]] || fail "missing newline not handled"
[[ $(count_lines "dtparam=audio=off" "$LED_BOOT_CONFIG") == 1 ]] || fail "audio line added twice"
no_leftovers

echo "system: nothing to change means no reboot and a start, even with --reboot"
reset_boot 'dtparam=audio=off'
mkdir -p "$LED_MODPROBE_DIR"
echo "blacklist snd_bcm2835" >"$blacklist"
fresh
installer client --server 10.6.6.6 --reboot || fail "install"
[[ ! -e $backup ]] || fail "a backup was made without a change"
[[ $(cat "$LED_BOOT_CONFIG") == "dtparam=audio=off" ]] || fail "boot config changed"
[[ ! -e $FAKE_STATE/reboot ]] || fail "--reboot without a change rebooted"
[[ $(cat "$FAKE_STATE/client") == active ]] || fail "service not started"
grep -q "journalctl -u led-client.service" "$work/log" || fail "no log command"

echo "system: --reboot with a change enables the service and reboots once"
reset_boot 'dtparam=audio=on'
fresh
installer client --server 10.6.6.6 --reboot || fail "install"
[[ $(count_lines reboot "$FAKE_STATE/reboot") == 1 ]] || fail "the reboot command did not run exactly once"
grep -qx "enable led-client.service" "$FAKE_STATE/calls" || fail "service not enabled"
! grep -q "^start " "$FAKE_STATE/calls" || fail "started before the reboot"

echo "system: no server address enables the service and does not start it"
reset_boot 'dtparam=audio=off'
mkdir -p "$LED_MODPROBE_DIR"
echo "blacklist snd_bcm2835" >"$blacklist"
fresh
installer client || fail "install"
grep -qx "enable led-client.service" "$FAKE_STATE/calls" || fail "service not enabled"
! grep -q "^start " "$FAKE_STATE/calls" || fail "started without a server address"
[[ ! -e $FAKE_STATE/reboot ]] || fail "rebooted"

echo "system: a start that fails prints the log and keeps the install"
fresh
if FAKE_START_FAIL=client installer client --server 10.6.6.6; then fail "a failed start was reported as success"; fi
grep -q "journal line: -u led-client.service" "$work/log" || fail "no log lines after a failed start"
assert_version "$client" v1.0.0
! grep -q "^stop " "$FAKE_STATE/calls" || fail "a failed first start was rolled back"

echo "system: --no-system, --no-service and the server install touch no system file"
reset_boot 'dtparam=audio=on'
fresh
installer client --server 10.6.6.6 --no-system --reboot || fail "install with --no-system"
installer client --server 10.6.6.6 --no-service || fail "install with --no-service"
installer server || fail "server install"
[[ $(cat "$LED_BOOT_CONFIG") == "dtparam=audio=on" ]] || fail "boot config changed"
[[ ! -e $backup && ! -e $LED_MODPROBE_DIR && ! -e $FAKE_STATE/apt && ! -e $FAKE_STATE/reboot ]] ||
  fail "a system file or apt was used"

echo "system: a failed install or config step leaves the boot files alone"
reset_boot 'dtparam=audio=on'
fresh
rm -rf "$LED_ROOT"
if FAKE_PIP_FAIL=1 installer client --server 10.6.6.6; then fail "pip failure ignored"; fi
fresh
if LED_CONFIG_PYTHON=$work/badpy installer client --leds 5; then fail "failed edit accepted"; fi
[[ $(cat "$LED_BOOT_CONFIG") == "dtparam=audio=on" ]] || fail "boot config changed after a failure"
[[ ! -e $backup && ! -e $LED_MODPROBE_DIR ]] || fail "boot files written after a failure"

real_awk=$(command -v awk)
real_mv=$(command -v mv)
real_mktemp=$(command -v mktemp)
real_cp=$(command -v cp)
mkdir "$work/bootstubs"
cat >"$work/bootstubs/awk" <<FAKE
#!/usr/bin/env bash
if [[ \$* == *dtparam=audio* ]]; then
  case \${FAKE_BOOT_FAIL:-} in
    awk) exit 1 ;;
    empty) [[ \$* == *emit=1* ]] && exit 0 ;;
    short) [[ \$* != *emit=1* ]] || { "$real_awk" "\$@" | head -c 3; exit 0; } ;;
  esac
fi
exec "$real_awk" "\$@"
FAKE
cat >"$work/bootstubs/mv" <<FAKE
#!/usr/bin/env bash
last=\${@: -1}
if [[ \$last == "\$LED_BOOT_CONFIG" ]]; then
  case \${FAKE_BOOT_FAIL:-} in
    mv) exit 1 ;;
    term) kill -TERM \$PPID; sleep 2; exit 1 ;;
  esac
fi
if [[ \$last == *.led-backup && \${FAKE_BOOT_FAIL:-} == backupmv ]]; then exit 1; fi
exec "$real_mv" "\$@"
FAKE
cat >"$work/bootstubs/mktemp" <<FAKE
#!/usr/bin/env bash
tmpl=\${@: -1}
case \${FAKE_BOOT_FAIL:-}:\$tmpl in
  mktemp-config:*/config.txt.XXXXXX | mktemp-backup:*.led-backup.XXXXXX | mktemp-conf:*snd-blacklist.conf.XXXXXX) exit 1 ;;
  full-config:*/config.txt.XXXXXX | full-conf:*snd-blacklist.conf.XXXXXX)
    out=\$("$real_mktemp" "\$@") || exit 1
    rm -f -- "\$out"
    ln -s /dev/full "\$out" || exit 1
    echo "\$out"
    exit 0
    ;;
esac
exec "$real_mktemp" "\$@"
FAKE
cat >"$work/bootstubs/cp" <<FAKE
#!/usr/bin/env bash
last=\${@: -1}
if [[ \$last == *.led-backup.* ]]; then
  case \${FAKE_BOOT_FAIL:-} in
    cp) exit 1 ;;
    cpshort) "$real_cp" "\$@"; : >"\$last"; exit 0 ;;
  esac
fi
exec "$real_cp" "\$@"
FAKE
chmod +x "$work/bootstubs/"*

# boot_case ORIGINAL EXPECTED: runs an install on a boot config with these bytes (printf %b escapes).
boot_case() {
  reset_boot
  printf '%b' "$1" >"$LED_BOOT_CONFIG"
  printf '%b' "$2" >"$work/expected"
  fresh
  installer client --server 10.6.6.6 || fail "install for: $1"
  cmp -s "$work/expected" "$LED_BOOT_CONFIG" || fail "wrong boot config for $1: $(od -c "$LED_BOOT_CONFIG" | head -n 5)"
  no_leftovers
}
echo "system: boot config formats"
boot_case 'gpu_mem=16\r\ndtparam=audio=on\r\n' 'gpu_mem=16\r\ndtparam=audio=off\r\n'
boot_case 'gpu_mem=16\r\n' 'gpu_mem=16\r\ndtparam=audio=off\r\n'
boot_case '\xef\xbb\xbfdtparam=audio=on\n' '\xef\xbb\xbfdtparam=audio=off\n'
boot_case 'gpu=1\n[all]\nfoo=1\n' 'gpu=1\n[all]\nfoo=1\ndtparam=audio=off\n'
boot_case 'gpu=1\n  [all]  \nfoo=1\n' 'gpu=1\n  [all]  \nfoo=1\ndtparam=audio=off\n'
boot_case '[pi4]\ndtparam=audio=on\n' '[pi4]\ndtparam=audio=on\n[all]\ndtparam=audio=off\n'
boot_case '[cm4]\ndtparam=audio=off\n' '[cm4]\ndtparam=audio=off\n[all]\ndtparam=audio=off\n'
boot_case '[cm4] # board\nx=1\n' '[cm4] # board\nx=1\n[all]\ndtparam=audio=off\n'
boot_case '[cm4]\nx=1\n[all]\ndtparam=audio=on\n' '[cm4]\nx=1\n[all]\ndtparam=audio=off\n'
boot_case '  dtparam=audio=on  \nx=1' 'dtparam=audio=off\nx=1\n'

echo "system: a modprobe file without a trailing newline keeps its line"
reset_boot 'gpu_mem=16'
mkdir -p "$LED_MODPROBE_DIR"
printf 'blacklist other' >"$blacklist"
fresh
installer client --server 10.6.6.6 || fail "install"
[[ $(cat "$blacklist") == $'blacklist other\nblacklist snd_bcm2835' ]] || fail "modprobe file wrong: $(cat "$blacklist")"

echo "system: a missing boot config file is skipped"
fresh
reset_boot
LED_BOOT_CONFIG=$work/boot/nothing.txt installer client --server 10.6.6.6 || fail "install with a missing boot config"
[[ ! -e $work/boot/nothing.txt && ! -e $LED_MODPROBE_DIR ]] || fail "files written without a boot config"
[[ $(cat "$FAKE_STATE/client") == active ]] || fail "service not started without a boot config"

# boot_fails MODE [off]: the boot step fails; the install stays, nothing starts, nothing reboots, exit is non-zero.
# The boot config is unchanged, or with "off" it holds the new audio line (the modprobe step failed).
boot_fails() {
  local mode=$1 expect=${2:-orig}
  reset_boot 'gpu_mem=16' 'dtparam=audio=on'
  cp "$LED_BOOT_CONFIG" "$work/orig"
  printf 'gpu_mem=16
dtparam=audio=off
' >"$work/changed"
  fresh
  if FAKE_BOOT_FAIL=$mode PATH=$work/bootstubs:$PATH installer client --server 10.6.6.6 --reboot 2>/dev/null; then
    fail "a failed boot step ($mode) was reported as success"
  fi
  if [[ $expect == off ]]; then
    cmp -s "$work/changed" "$LED_BOOT_CONFIG" || fail "boot config wrong after $mode"
    grep -q "snd-blacklist.conf" "$work/log" || fail "no modprobe hint after $mode"
  else
    cmp -s "$work/orig" "$LED_BOOT_CONFIG" || fail "boot config changed after $mode"
  fi
  case $mode in
    mktemp-backup | cp | cpshort | backupmv) [[ ! -s $backup ]] || fail "partial backup after $mode" ;;
  esac
  no_leftovers
  [[ ! -e $LED_MODPROBE_DIR || -z $(ls "$LED_MODPROBE_DIR") ]] || fail "modprobe file or temp file left after $mode"
  [[ ! -e $FAKE_STATE/reboot ]] || fail "rebooted after $mode"
  ! grep -q "^start " "$FAKE_STATE/calls" || fail "started after $mode"
  grep -qx "enable led-client.service" "$FAKE_STATE/calls" || fail "service not enabled after $mode"
  [[ -f $LED_UNIT_DIR/led-client.service ]] || fail "unit file missing after $mode"
  assert_version "$client" v1.0.0
  grep -q "WARNING:" "$work/log" || fail "no warning for $mode"
}
full_ok() {
  ln -s /dev/full "$work/fl" 2>/dev/null && [[ -L $work/fl ]] && ! (echo x >>"$work/fl") 2>/dev/null
  local status=$?
  rm -f "$work/fl"
  return $status
}
echo "system: a failing boot step warns, keeps the install and starts nothing"
for mode in awk empty short mv mktemp-config mktemp-backup cp cpshort backupmv; do boot_fails "$mode"; done
grep -q "By hand" "$work/log" || fail "no hand instructions"
boot_fails mktemp-conf off
if full_ok; then
  boot_fails full-config
  boot_fails full-conf off
else
  echo "  (no /dev/full or symlinks here: write-failure checks skipped)"
fi

echo "system: an interrupted run leaves no temp file"
reset_boot 'dtparam=audio=on'
cp "$LED_BOOT_CONFIG" "$work/orig"
fresh
if FAKE_BOOT_FAIL=term PATH=$work/bootstubs:$PATH installer client --server 10.6.6.6 2>/dev/null; then fail "a terminated run succeeded"; fi
cmp -s "$work/orig" "$LED_BOOT_CONFIG" || fail "boot config changed by a terminated run"
no_leftovers

echo "system: a symlinked boot config is not touched"
reset_boot 'dtparam=audio=on'
mv "$LED_BOOT_CONFIG" "$work/boot/real.txt"
if ln -s "$work/boot/real.txt" "$LED_BOOT_CONFIG" 2>/dev/null && [[ -L $LED_BOOT_CONFIG ]]; then
  fresh
  if installer client --server 10.6.6.6; then fail "symlinked boot config accepted"; fi
  [[ $(cat "$work/boot/real.txt") == "dtparam=audio=on" && ! -e $LED_MODPROBE_DIR ]] || fail "symlink target changed"
  ! grep -q "^start " "$FAKE_STATE/calls" || fail "started with a symlinked boot config"
else
  echo "  (no symlinks here: symlink check skipped)"
fi

echo "system: --reboot without a server address does not reboot"
reset_boot 'dtparam=audio=on'
fresh
installer client --reboot || fail "install"
[[ ! -e $FAKE_STATE/reboot ]] || fail "rebooted without a server address"
grep -q "not rebooting" "$work/log" || fail "no message"

echo "system: the messages say what is true"
fresh
printf '%s\n' '' '' '' '' '' >"$work/tty"
LED_TTY=$work/tty installer client || fail "install with empty answers"
grep -q "no server address was entered" "$work/log" || fail "no message after empty answers"
! grep -q "none could be asked" "$work/log" || fail "claims nobody was asked"
grep -q "template address until it is set" "$work/log" || fail "no template address note"
fresh
installer client --no-service || fail "install without service"
grep -q "WARNING: no server address was given\." "$work/log" || fail "no message for --no-service"
! grep -q "none could be asked" "$work/log" || fail "wrong message for --no-service"

echo "system: the start decision reads config.json"
reset_boot 'dtparam=audio=off'
mkdir -p "$LED_MODPROBE_DIR"
echo "blacklist snd_bcm2835" >"$blacklist"
fresh
installer client || fail "install with the template address"
installer client || fail "re-run with the template address"
! grep -q "^start " "$FAKE_STATE/calls" || fail "started on the template address"
fresh
installer client --server 10.7.7.7 || fail "install"
echo inactive >"$FAKE_STATE/client"
installer client || fail "re-run without --server"
[[ $(cat "$FAKE_STATE/client") == active ]] || fail "a real address in config.json did not start the service"
echo failed >"$FAKE_STATE/client"
installer client || fail "re-run with a failed unit"
[[ $(cat "$FAKE_STATE/client") == active ]] || fail "a failed unit was not started"
grep -qx "reset-failed led-client.service" "$FAKE_STATE/calls" || fail "the failed state was not reset"
echo activating >"$FAKE_STATE/client"
if installer client; then fail "a unit that does not stay up was accepted"; fi
grep -q "journal line" "$work/log" || fail "no log lines for a unit that does not stay up"

echo "system: update runs no system step"
reset_boot 'dtparam=audio=off'
mkdir -p "$LED_MODPROBE_DIR"
echo "blacklist snd_bcm2835" >"$blacklist"
fresh
installer client --server 10.6.6.6 || fail "install"
reset_boot 'dtparam=audio=on'
latest v2.0.0
: >"$FAKE_STATE/apt"
update || fail "update"
assert_version "$client" v2.0.0
[[ $(cat "$LED_BOOT_CONFIG") == "dtparam=audio=on" ]] || fail "led-update changed the boot config"
[[ ! -s $FAKE_STATE/apt && ! -e $FAKE_STATE/reboot ]] || fail "led-update used apt or rebooted"

echo "strip key: a new server gets one once and prints the command for a strip"
if command -v python3 >/dev/null 2>&1 && python3 -c 'import json' >/dev/null 2>&1; then
  export LED_CONFIG_PYTHON=python3
else
  export LED_CONFIG_PYTHON=python
fi
server_key() {
  "$LED_CONFIG_PYTHON" -c 'import json, sys
print(json.load(open(sys.argv[1]))["websocket"].get("key", "none"))' "$server/config.json"
}
fresh
installer server || fail "install"
key=$(server_key)
[[ $key =~ ^[0-9a-f]{32}$ ]] || fail "a new server has no strip key: $key"
grep -q -- "bash -s -- client --server .* --key $key" "$work/log" || fail "the command for a strip is not printed"
installer server || fail "second install"
[[ $(server_key) == "$key" ]] || fail "the key changed"
update --strip-command || fail "--strip-command"
grep -q -- "--key $key" "$work/log" || fail "--strip-command does not print the key"

echo "strip key: an update adds a missing key when the unit starts, and keeps an empty one"
"$LED_CONFIG_PYTHON" -c 'import json, sys
json.dump({"websocket": {"port": 9001}, "mine": 1}, open(sys.argv[1], "w"))' "$server/config.json"
chmod 640 "$server/config.json"
update --recover || fail "recover"
[[ $(server_key) =~ ^[0-9a-f]{32}$ ]] || fail "--recover added no key"
[[ $(stat -c %a "$server/config.json") == 640 ]] || fail "the key changed the mode of the config"
grep -q '"mine": 1' "$server/config.json" || fail "adding the key lost a setting"
update --strip-command || fail "--strip-command"
grep -q -- "--server-port 9001" "$work/log" || fail "the strip port is missing in the command"
"$LED_CONFIG_PYTHON" -c 'import json, sys
json.dump({"websocket": {"key": ""}}, open(sys.argv[1], "w"))' "$server/config.json"
update --recover || fail "recover"
update || fail "update"
[[ -z $(server_key | tr -d '\r') ]] || fail "an empty key was replaced"
update --strip-command || fail "--strip-command"
grep -q "strip key is off" "$work/log" || fail "no note about the switched off key"
! grep -q -- "--key" "$work/log" || fail "a key option without a key"

echo "strip key: --key lands in the client config, which only root reads"
fresh
installer client --server 10.6.6.6 --key abcDEF12_-x --no-system || fail "install with a key"
grep -q '"key": "abcDEF12_-x"' "$client/config.json" || fail "the key is not in the client config"
[[ $(stat -c %a "$client/config.json") == 600 ]] || fail "the client config with a key is readable"
if installer client --key 'no spaces here' --no-system; then fail "a bad key was accepted"; fi

echo "PASS"
