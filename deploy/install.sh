#!/usr/bin/env bash
set -euo pipefail
umask 022

usage() {
  cat <<'EOF'
usage:
  sudo bash install.sh client|server [--version vX.Y.Z]   install a part
  sudo bash install.sh client [client options]            install the client and configure it
  sudo led-update [--version vX.Y.Z]                      update every installed part
  sudo led-update --rollback                              restore the previous version
  sudo led-update --strip-command                         on the server: print the command for a strip
  led-update --recover                                    undo an interrupted swap (the units run this)

options:
  --no-service   do not touch systemd, unit files, users or file owners

client options (applied to config.json on every run that gives them):
  --server HOST        server address
  --server-port N      server port
  --key KEY            strip key of the server (see led-update --strip-command)
  --leds N             number of LEDs
  --pin N              GPIO pin of the strip
  --name NAME          strip name (a systemd drop-in, needs the service)
  --no-schedule        turn the sunset schedule off
  --reboot             reboot at the end if the boot needs it (boot settings changed, audio still loaded)
  --no-system          do not use apt and do not change boot settings
  Missing values are asked for on a first install, when the terminal can be read.
  Without --no-system and --no-service, the client install also does this:
    installs python3-venv, build-essential and python3-dev with apt, only when needed;
    turns the audio output off (dtparam=audio=off, blacklist snd_bcm2835) to free GPIO 18;
    starts the service, or enables it and asks for a reboot if the boot settings changed.
  The audio change follows general rpi_ws281x guidance and is not tested on hardware.

environment, for tests:
  LED_ROOT             install root (default /opt/led-controller); setting it also drops the root check
  LED_RELEASE_BASE     release URL, may be file:// (default: the GitHub releases of this project)
  LED_BIN_DIR          directory for led-update (default /usr/local/bin)
  LED_UNIT_DIR         directory for unit files (default /etc/systemd/system)
  LED_SYSTEMCTL        systemctl command (default systemctl)
  LED_SKIP_USER        1: do not create the service user or change file owners
  LED_PYTHON           python that creates the venv (default python3)
  LED_HEALTH_SECONDS   how long a started service must stay up (default 15)
  LED_TTY              file the answers are read from (default /dev/tty)
  LED_CONFIG_PYTHON    python that edits config.json (default: the client venv)
  LED_APT              apt-get command (default apt-get)
  LED_BOOT_CONFIG      boot config file (default /boot/firmware/config.txt, else /boot/config.txt)
  LED_MODPROBE_DIR     directory for snd-blacklist.conf (default /etc/modprobe.d)
  LED_PROC_MODULES     module list to check for a loaded audio module (default /proc/modules)
  LED_REBOOT           reboot command (default: systemctl reboot)
  LED_JOURNALCTL       journalctl command (default journalctl)
EOF
}

repo_url=https://github.com/LetsGaming/LED-Controller-Websocket/releases
release_base=${LED_RELEASE_BASE:-$repo_url}
root=${LED_ROOT:-/opt/led-controller}
bin_dir=${LED_BIN_DIR:-/usr/local/bin}
unit_dir=${LED_UNIT_DIR:-/etc/systemd/system}
systemctl=${LED_SYSTEMCTL:-systemctl}
python=${LED_PYTHON:-python3}
health_seconds=${LED_HEALTH_SECONDS:-15}
tty=${LED_TTY:-/dev/tty}
apt=${LED_APT:-apt-get}
proc_modules=${LED_PROC_MODULES:-/proc/modules}
modprobe_dir=${LED_MODPROBE_DIR:-/etc/modprobe.d}
journalctl=${LED_JOURNALCTL:-journalctl}
read -ra reboot_cmd <<<"${LED_REBOOT:-$systemctl reboot}"
server_user=led
all_parts=(client server)

use_service=1
prepare_system=0
apt_updated=0
reboot_needed=0
boot_failed=0
asked_server=0
restart_hinted=0
boot_tmp=
work=
created_root=
created_dirs=()
staged_dirs=()
stopped_unit=
locked=
declare -A opt=()

log() { echo "$*"; }

die() {
  echo "error: $*" >&2
  exit 1
}

check_path() {
  [[ $2 =~ ^/[A-Za-z0-9._/-]+$ && $2 != */ && $2 != *//* && "$2/" != */../* && "$2/" != */./* ]] ||
    die "$1 must be a plain absolute path, not: $2"
}

# The only recursive delete in this script. It refuses every path outside the install root.
remove_tree() {
  local path=$1
  [[ -n $root && -n $path && $path == "$root"/?* && "$path/" != */../* ]] ||
    die "refusing to delete: $path"
  rm -rf -- "$path"
}

# A rename is atomic, so a power cut cannot leave a half-deleted tree under the old name.
discard() {
  local path=$1
  [[ -e $path || -L $path ]] || return 0
  remove_tree "$path.trash"
  mv -- "$path" "$path.trash"
  remove_tree "$path.trash"
}

unit_name() { echo "led-$1.service"; }

service_state() {
  local state
  state=$("$systemctl" is-active "$(unit_name "$1")" 2>/dev/null) || true
  echo "${state:-inactive}"
}

check_entry() {
  case $1 in
    "" | . | .. | */* | config.json | saved_animation.json | saved_animation.json.tmp | logs | \
      .new | .previous | .restore | .swap-in | .swap-out | *.trash)
      die "unexpected entry in a release: $1"
      ;;
  esac
}

write_marker() {
  local file=$1
  shift
  printf '%s\n' "$@" >"$file.tmp"
  mv -f -- "$file.tmp" "$file"
  sync
}

# The new version is in place: the replaced one goes, so a second rollback cannot return to it.
finish_restore() {
  local dir=$root/$1
  discard "$dir/.previous"
  rmdir -- "$dir/.restore"
  sync
}

# Safe to run again after an interruption at any point.
recover_part() {
  local dir=$root/$1 entry
  if [[ -f $dir/.swap-in ]]; then
    while IFS= read -r entry; do
      [[ -n $entry ]] || continue
      check_entry "$entry"
      [[ -e $dir/$entry || -L $dir/$entry ]] || continue
      # During a rollback this is the only copy of the version being restored.
      if [[ -d $dir/.restore ]]; then
        mv -- "$dir/$entry" "$dir/.restore/"
      else
        remove_tree "$dir/$entry"
      fi
    done <"$dir/.swap-in"
    write_marker "$dir/.swap-out" ""
    rm -f -- "$dir/.swap-in"
    sync
  fi
  if [[ -f $dir/.swap-out ]]; then
    if [[ -d $dir/.previous ]]; then
      while IFS= read -r -d '' entry; do
        mv -- "$entry" "$dir/"
      done < <(find "$dir/.previous" -mindepth 1 -maxdepth 1 -print0)
      rmdir -- "$dir/.previous"
    fi
    sync
    rm -f -- "$dir/.swap-out"
    sync
    log "$1: undid an interrupted update"
  fi
  if [[ -d $dir/.restore ]]; then
    if [[ -z $(find "$dir/.restore" -mindepth 1 -maxdepth 1) ]]; then
      finish_restore "$1"
    else
      if [[ -d $dir/.previous ]]; then rmdir -- "$dir/.previous"; fi
      mv -- "$dir/.restore" "$dir/.previous"
      sync
    fi
  fi
}

needs_recovery() {
  [[ -f $root/$1/.swap-in || -f $root/$1/.swap-out || -d $root/$1/.restore ]]
}

# Moves the release in $dir/<source> into place and keeps the replaced one in $dir/.previous.
swap_part() {
  local part=$1 dir=$root/$1 source=$root/$1/$2 entry
  local -a new=() old=()
  local -A seen=()

  while IFS= read -r entry; do
    check_entry "$entry"
    new+=("$entry")
  done <"$source/.files"

  if [[ -f $dir/.files ]]; then
    while IFS= read -r entry; do
      check_entry "$entry"
      seen[$entry]=1
    done <"$dir/.files"
  fi
  for entry in "${new[@]}"; do seen[$entry]=1; done
  for entry in "${!seen[@]}"; do
    if [[ -e $dir/$entry || -L $dir/$entry ]]; then old+=("$entry"); fi
  done

  discard "$dir/.previous"
  mkdir -- "$dir/.previous"
  sync

  write_marker "$dir/.swap-out" ""
  for entry in "${old[@]}"; do mv -- "$dir/$entry" "$dir/.previous/"; done
  sync
  write_marker "$dir/.swap-in" "${new[@]}"
  rm -f -- "$dir/.swap-out"
  for entry in "${new[@]}"; do mv -- "$source/$entry" "$dir/"; done
  sync
  rm -f -- "$dir/.swap-in"
  sync

}

# Not through .new: a later run deletes that as a leftover.
restore_previous() {
  local dir=$root/$1
  mv -- "$dir/.previous" "$dir/.restore"
  sync
  swap_part "$1" .restore
  finish_restore "$1"
}

stop_service() {
  [[ $(service_state "$1") != inactive ]] || return 0
  stopped_unit=$(unit_name "$1")
  "$systemctl" stop "$stopped_unit" || die "cannot stop $stopped_unit"
}

start_service() {
  local unit
  unit=$(unit_name "$1")
  stopped_unit=
  "$systemctl" start "$unit"
}

stays_up() {
  local second
  for ((second = 0; second < health_seconds; second++)); do
    sleep 1
    [[ $(service_state "$1") == active ]] || return 1
  done
  [[ $(service_state "$1") == active ]]
}

install_unit() {
  local part=$1 unit target
  unit=$(unit_name "$part")
  target=$unit_dir/$unit
  mkdir -p -- "$unit_dir"
  if [[ -f $target ]] && ! grep -qF "WorkingDirectory=$root/$part" "$target"; then
    # An older install under this unit name must not keep running beside the new one.
    if [[ $(service_state "$part") != inactive ]]; then
      "$systemctl" stop "$unit" || die "cannot stop $unit"
    fi
    cp -- "$target" "$target.bak"
    log "$part: saved the old unit file as $target.bak"
  fi
  sed -e "s|/opt/led-controller|$root|g" -e "s|/usr/local/bin/led-update|$bin_dir/led-update|g" \
    "$root/$part/$unit" >"$target.tmp"
  chmod 644 "$target.tmp"
  sync
  mv -f -- "$target.tmp" "$target"
  "$systemctl" daemon-reload
}

ensure_server_user() {
  local group=(--user-group)
  ((use_service)) && [[ ${LED_SKIP_USER:-} != 1 ]] || return 0
  ! id -u "$server_user" >/dev/null 2>&1 || return 0
  if getent group "$server_user" >/dev/null; then group=(--gid "$server_user"); fi
  useradd --system "${group[@]}" --no-create-home --shell /usr/sbin/nologin "$server_user"
}

# Creates the strip key of the server once. A key that is set, also to "", stays.
# The units call this with --recover, because the update from a release without strip keys runs
# that release's installer. It must never stop a start.
ensure_server_key() {
  local config=$root/server/config.json python=${LED_CONFIG_PYTHON:-$root/server/.venv/bin/python}
  [[ -f $config && ! -L $config && ! -L $root/server ]] || return 0
  "$python" -I - "$config" <<'PY' || echo "warning: no strip key could be written to $config" >&2
import json, os, secrets, stat, sys, tempfile

path = sys.argv[1]
with open(path, encoding="utf-8-sig") as handle:
    data = json.load(handle)
section = data.setdefault("websocket", {})
if "key" in section:
    sys.exit()
section["key"] = secrets.token_hex(16)
info = os.stat(path)
descriptor, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".config.json.")
with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
    json.dump(data, handle, indent=2)
os.chmod(temporary, stat.S_IMODE(info.st_mode))
if hasattr(os, "chown"):
    os.chown(temporary, info.st_uid, info.st_gid)
os.replace(temporary, path)
PY
}

# Prints what to run on a strip Pi: it installs a new strip, or updates one and gives it the key.
print_strip_command() {
  local config=$root/server/config.json python=${LED_CONFIG_PYTHON:-$root/server/.venv/bin/python}
  local values key port address options
  values=$("$python" -I - "$config" 2>/dev/null <<'PY'
import json, sys

with open(sys.argv[1], encoding="utf-8-sig") as handle:
    websocket = json.load(handle).get("websocket", {})
print(websocket.get("port", 8888))
print(websocket.get("key", ""))
PY
  ) || return 1
  [[ -n $values ]] || return 1
  port=${values%%$'\n'*}
  key=
  [[ $values != *$'\n'* ]] || key=${values#*$'\n'}
  port=${port%$'\r'}
  key=${key%$'\r'}
  address=$(hostname -I 2>/dev/null | awk '{print $1}') || address=
  [[ -n $address ]] || address=SERVER-ADDRESS
  options="--server $address"
  [[ $port == 8888 ]] || options+=" --server-port $port"
  if [[ -n $key ]]; then
    options+=" --key $(printf '%q' "$key")"
  else
    log "the strip key is off (websocket.key is empty): every device on the network can register a strip"
  fi
  log ""
  log "Run this on the Pi of a strip. It installs a new strip, or updates an existing one and keeps its settings:"
  log ""
  log "  curl -fsSL $repo_url/latest/download/install.sh | sudo bash -s -- client $options"
  log ""
}

prepare_server_logs() {
  local logs=$root/server/logs
  [[ ! -L $logs ]] || die "$logs is a symlink"
  mkdir -p -- "$logs"
  [[ ${LED_SKIP_USER:-} != 1 ]] || return 0
  chown -R -h "$server_user:" "$logs"
}

# config.json can hold the broker password, and the service user only reads it.
protect_server_config() {
  local config=$root/server/config.json
  [[ ! -L $config ]] || die "$config is a symlink"
  if [[ ${LED_SKIP_USER:-} != 1 ]]; then chown "root:$server_user" "$config"; fi
  chmod 640 "$config"
}

service_user_in_group() {
  [[ " $(id -nG "$server_user" 2>/dev/null) " == *" $server_user "* ]]
}

# Dies for what would make protect_server_config fail, or leave the server unable to read its config.
check_server_config() {
  local config=$root/server/config.json
  ((use_service)) || return 0
  [[ ! -L $config ]] || die "$config is a symlink. Replace it with a file. Nothing changed."
  [[ ${LED_SKIP_USER:-} != 1 ]] || return 0
  id -u "$server_user" >/dev/null 2>&1 || return 0
  service_user_in_group || die "user $server_user is not in group $server_user. Run: sudo groupadd -f $server_user && sudo usermod -aG $server_user $server_user. Nothing changed."
}

# An update from a version without this protection runs the old script, but the unit runs the new
# one with --recover on each start. It must never stop that start.
protect_config_on_start() {
  local config=$root/server/config.json
  ((use_service)) && [[ ! -L $root/server ]] || return 0
  if [[ -L $config ]]; then
    echo "warning: $config is a symlink, its owner and mode stay" >&2
    return 0
  fi
  [[ -f $config ]] || return 0
  if [[ ${LED_SKIP_USER:-} != 1 ]]; then
    id -u "$server_user" >/dev/null 2>&1 && getent group "$server_user" >/dev/null || return 0
    if ! service_user_in_group; then
      echo "warning: user $server_user is not in group $server_user, $config stays as it is" >&2
      return 0
    fi
    if ! chown "root:$server_user" "$config"; then
      echo "warning: cannot change the owner of $config" >&2
      return 0
    fi
  fi
  chmod 640 "$config" || echo "warning: cannot change the mode of $config" >&2
}

fetch() {
  local url=$1 target=$2
  curl -fsSL --retry 3 --proto '=https,file' --proto-redir '=https' -o "$target" "$url" ||
    die "download failed: $url"
}

fetch_asset() {
  local name=$1 line
  fetch "$download_url/$name" "$work/$name"
  line=$(awk -v name="$name" '$2 == name || $2 == "*" name { print; exit }' "$work/SHA256SUMS")
  [[ -n $line ]] || die "SHA256SUMS does not list $name"
  (cd "$work" && printf '%s\n' "$line" | sha256sum -c - >/dev/null 2>&1) ||
    die "checksum mismatch: $name"
}

read_id() {
  local id=0
  if [[ -f $1 ]]; then id=$(<"$1"); fi
  [[ $id =~ ^[0-9]+$ ]] || id=0
  echo "$id"
}

# The parts' own ids count too, in case a power cut came before .last-update was written.
last_update() {
  local last part id
  last=$(read_id "$root/.last-update")
  for part in "${all_parts[@]}"; do
    id=$(read_id "$root/$part/.update-id")
    if ((id > last)); then last=$id; fi
  done
  echo "$last"
}

apt_install() {
  command -v "$apt" >/dev/null 2>&1 || return 1
  if ((!apt_updated)); then
    DEBIAN_FRONTEND=noninteractive "$apt" -o DPkg::Lock::Timeout=120 update </dev/null || echo "warning: apt update failed" >&2
    apt_updated=1
  fi
  log "installing with apt: $*"
  DEBIAN_FRONTEND=noninteractive "$apt" -o DPkg::Lock::Timeout=120 install -y --no-install-recommends "$@" </dev/null
}

# Builds the new release in $root/<part>/.new, or sets is_current if that version is installed.
stage_part() {
  local part=$1 dir=$root/$1 staged=$root/$1/.new asset=led-$1.tar.gz main entry version file
  [[ $part == client ]] && main=main.py || main=app.py

  is_current=0
  fetch_asset "$asset"

  if [[ ! -d $dir ]]; then
    mkdir -- "$dir"
    created_dirs+=("$dir")
  fi
  discard "$staged"
  mkdir -- "$staged"
  staged_dirs+=("$staged")
  tar -xzf - -C "$staged" --no-same-owner <"$work/$asset"

  for entry in VERSION "$main" "$(unit_name "$part")" requirements.txt config_structure.json; do
    [[ -f $staged/$entry ]] || die "$asset: $entry is missing"
  done
  version=$(<"$staged/VERSION")
  [[ -z $requested || $version == "$requested" || v$version == "$requested" ]] ||
    die "$asset holds $version, not $requested"

  if [[ -f $dir/VERSION && $(<"$dir/VERSION") == "$version" ]] &&
    "$dir/.venv/bin/python" -I -c 'import websockets' >/dev/null 2>&1; then
    log "$part: already at $version"
    discard "$staged"
    is_current=1
    return 0
  fi

  log "$part: preparing $version"
  "$python" -I -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
    die "Python 3.11 or newer is required ($python is older or does not run). Nothing changed."
  local venv_error="cannot create a venv. On Debian: sudo apt install python3-venv. Nothing changed."
  if ! "$python" -I -m venv "$staged/.venv"; then
    if [[ $part == client ]] && ((prepare_system)) && apt_install python3-venv; then
      [[ ! -e $staged/.venv ]] || remove_tree "$staged/.venv"
      "$python" -I -m venv "$staged/.venv" || die "$venv_error"
    else
      die "$venv_error"
    fi
  fi
  pip_install() {
    "$staged/.venv/bin/python" -I -m pip install --disable-pip-version-check -r "$staged/requirements.txt"
  }
  if ! pip_install &&
    ! { [[ $part == client ]] && ((prepare_system)) && apt_install build-essential python3-dev && pip_install; }; then
    [[ $part != client ]] ||
      echo "rpi_ws281x may need a compiler: sudo apt install build-essential python3-dev" >&2
    die "$part: pip failed. Nothing changed."
  fi

  # pip writes the venv path into its scripts, and the venv moves one level up.
  while IFS= read -r -d '' file; do
    if grep -qIF "$staged/.venv" "$file"; then
      sed -i "s|$staged/.venv|$dir/.venv|g" "$file"
    fi
  done < <(find "$staged/.venv" -maxdepth 2 -type f -print0)

  echo "$update_id" >"$staged/.update-id"
  (cd "$staged" && find . -mindepth 1 -maxdepth 1 ! -name .files | sed 's|^\./||') >"$work/files"
  echo .files >>"$work/files"
  cp -- "$work/files" "$staged/.files"
  chmod -R u+rwX,go+rX,go-w "$staged"
  sync
}

# Prints the problem and fails, so a prompt can ask again.
check_value() {
  local kind=$1 value=$2 host_re='^([A-Za-z0-9][A-Za-z0-9._-]*|\[[0-9A-Fa-f:.]+\])$'
  case $kind in
    server)
      [[ $value =~ $host_re ]] || {
        printf 'the server address must be a host name, an IPv4 address or an IPv6 address in brackets like [::1], not: %q\n' "$value"
        return 1
      }
      ;;
    key)
      [[ $value =~ ^[A-Za-z0-9_-]{8,128}$ ]] || {
        echo "the strip key must be 8 to 128 letters, digits, - or _"
        return 1
      }
      ;;
    port | leds | pin)
      local min=1 max=65535
      [[ $kind != leds ]] || max=10000
      if [[ $kind == pin ]]; then
        min=0
        max=40
      fi
      if [[ ! $value =~ ^[0-9]{1,5}$ ]] || ((10#$value < min || 10#$value > max)); then
        echo "the $kind must be a whole number from $min to $max"
        return 1
      fi
      ;;
    name)
      [[ -n $value && ${#value} -le 128 && ! $value =~ [[:cntrl:]] ]] || {
        echo "the name must have 1 to 128 characters and no control characters"
        return 1
      }
      ;;
  esac
}

has_config_options() {
  local key
  for key in "${!opt[@]}"; do
    [[ $key == reboot || $key == no_system ]] || return 0
  done
  return 1
}

option_value() {
  local kind=$1 option=$2 message
  [[ $# -ge 3 ]] || die "$option needs a value"
  [[ $3 != --@(server|server-port|key|leds|pin|name|no-schedule|reboot|no-system|no-service|version) ]] ||
    die "$option needs a value"
  message=$(check_value "$kind" "$3") || die "$option: $message"
  opt[$kind]=$3
}

# Reads one answer from the terminal into opt[$1]. An empty answer or no answer keeps the template value.
ask() {
  local kind=$1 label=$2 answer message try
  for try in 1 2 3; do
    printf '%s' "$label" >&2
    IFS= read -r -u 8 answer || answer=
    if [[ -z $answer ]]; then
      if [[ $kind == server && $try == 1 ]]; then
        echo "The server address is empty. Enter it, or press Enter again to keep the template address." >&2
        continue
      fi
      return 0
    fi
    if message=$(check_value "$kind" "$answer"); then
      opt[$kind]=$answer
      return 0
    fi
    echo "$message" >&2
  done
  die "no valid answer for $kind. Nothing changed."
}

# A first install asks for what is missing. The script may come from a pipe, so stdin is never read.
prepare_client_options() {
  local config=$root/client/config.json
  [[ ! -e $config && ! -L $config ]] || return 0
  local need_name=0
  if ((use_service)) && [[ -z ${opt[name]:-} ]]; then need_name=1; fi
  if { [[ -z ${opt[server]:-} || -z ${opt[leds]:-} ]] || ((need_name)); } && (exec 8<"$tty") 2>/dev/null; then
    exec 8<"$tty"
    if [[ -z ${opt[server]:-} ]]; then
      asked_server=1
      ask server "LED controller server address (host or IP): "
    fi
    [[ -n ${opt[leds]:-} ]] || ask leds "Number of LEDs on the strip (Enter keeps the template value): "
    if ((need_name)); then ask name "Name of this strip (Enter uses the host name): "; fi
    exec 8<&-
  fi
  [[ -n ${opt[server]:-} ]] || {
    if ((!use_service)); then
      echo "WARNING: no server address was given." >&2
    elif ((asked_server)); then
      echo "WARNING: no server address was entered." >&2
    else
      echo "WARNING: no server address was given and none could be asked for." >&2
    fi
    echo "WARNING: $config keeps the template address. Set websocket.server_address there." >&2
  }
}

config_edits=()

build_config_edits() {
  config_edits=()
  [[ ! -v opt[server] ]] || config_edits+=("websocket.server_address:s:${opt[server]}")
  [[ ! -v opt[port] ]] || config_edits+=("websocket.server_port:k:${opt[port]}")
  [[ ! -v opt[key] ]] || config_edits+=("websocket.key:s:${opt[key]}")
  [[ ! -v opt[leds] ]] || config_edits+=("strip.LED_COUNT:n:${opt[leds]}")
  [[ ! -v opt[pin] ]] || config_edits+=("strip.LED_PIN:n:${opt[pin]}")
  [[ ! -v opt[no_schedule] ]] || config_edits+=("sunset_provider.disable_provider:b:true")
}

config_python() {
  if [[ -n ${LED_CONFIG_PYTHON:-} ]]; then
    echo "$LED_CONFIG_PYTHON"
  elif [[ -x $root/client/.new/.venv/bin/python ]]; then
    echo "$root/client/.new/.venv/bin/python"
  else
    echo "$root/client/.venv/bin/python"
  fi
}

# Keeps the owner, the mode and every key it does not set. -I: the script comes from stdin, so
# without it the current directory would be on the import path of a process that runs as root.
edit_config_file() {
  "$(config_python)" -I - "$1" "${config_edits[@]}" <<'PY'
import json, os, stat, sys, tempfile

path = sys.argv[1]
with open(path, encoding="utf-8") as handle:
    data = json.load(handle)
if not isinstance(data, dict):
    sys.exit("config.json must hold an object")
for item in sys.argv[2:]:
    key, kind, value = item.split(":", 2)
    *parents, leaf = key.split(".")
    node = data
    for name in parents:
        if not isinstance(node.get(name), dict):
            node[name] = {}
        node = node[name]
    if kind == "n":
        node[leaf] = int(value)
    elif kind == "b":
        node[leaf] = value == "true"
    elif kind == "k":
        node[leaf] = value if isinstance(node.get(leaf), str) else int(value)
    else:
        node[leaf] = value
info = os.stat(path)
handle, temp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".config.json.")
try:
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        json.dump(data, out, indent=4, ensure_ascii=False)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())
    os.chmod(temp, stat.S_IMODE(info.st_mode))
    if hasattr(os, "chown"):
        os.chown(temp, info.st_uid, info.st_gid)
    os.replace(temp, path)
except BaseException:
    os.unlink(temp)
    raise
PY
}

# Runs the edit on a copy before the swap, so a failure leaves the install untouched.
check_client_config() {
  local config=$root/client/config.json source
  build_config_edits
  ((${#config_edits[@]})) || return 0
  [[ ! -L $config ]] || die "$config is a symlink. Nothing changed."
  source=$config
  [[ -f $source ]] || source=$root/client/.new/config_structure.json
  [[ -f $source ]] || source=$root/client/config_structure.json
  cp -- "$source" "$work/config-check.json"
  edit_config_file "$work/config-check.json" ||
    die "cannot apply the options to $source. Nothing changed."
}

apply_client_config() {
  local config=$root/client/config.json
  build_config_edits
  ((${#config_edits[@]})) || return 0
  [[ ! -L $config ]] || die "$config is a symlink"
  edit_config_file "$config" || die "cannot edit $config"
  # The client runs as root, so nobody else needs to read the key.
  [[ ! -v opt[key] ]] || chmod 600 "$config"
  log "client: updated $config"
}

# The unit file is not copied, so a later release can change its ExecStart.
write_client_name() {
  local dropin_dir escaped bs=$'\\'
  dropin_dir=$unit_dir/$(unit_name client).d
  escaped=${opt[name]//"$bs"/"$bs$bs"}
  escaped=${escaped//\"/"$bs\""}
  escaped=${escaped//%/%%}
  mkdir -p -- "$dropin_dir"
  printf '[Service]\nEnvironment="LED_NAME=%s"\n' "$escaped" >"$dropin_dir/10-name.conf.tmp"
  chmod 644 "$dropin_dir/10-name.conf.tmp"
  sync
  mv -f -- "$dropin_dir/10-name.conf.tmp" "$dropin_dir/10-name.conf"
  "$systemctl" daemon-reload
}

write_config() {
  local dir=$root/$1
  [[ ! -e $dir/config.json && ! -L $dir/config.json ]] || return 0
  cp -- "$dir/config_structure.json" "$dir/config.json.tmp"
  sync
  mv -- "$dir/config.json.tmp" "$dir/config.json"
  log "$1: edit $dir/config.json before you start the service"
}

# Brings an installed part's config, user and unit in line with its current files.
configure_part() {
  local part=$1
  write_config "$part"
  if [[ $part == server ]]; then ensure_server_key; fi
  if [[ $part == client && $command == client ]]; then apply_client_config; fi
  ((use_service)) || return 0
  if [[ $part == server ]]; then
    prepare_server_logs
    protect_server_config
  fi
  install_unit "$part"
  if [[ $part == client && $command == client && -v opt[name] ]]; then write_client_name; fi
  if [[ $part == client && $command == client ]] && has_config_options &&
    [[ $(service_state client) != inactive ]]; then
    if [[ -v opt[key] ]]; then
      "$systemctl" restart "$(unit_name client)" || die "cannot restart $(unit_name client)"
      log "client: restarted with the new settings"
    else
      log "client: the running service still has the old settings. restart: sudo systemctl restart $(unit_name client)"
      restart_hinted=1
    fi
  fi
  if [[ $command == "$part" ]]; then "$systemctl" enable "$(unit_name "$part")"; fi
}

apply_part() {
  local part=$1 dir=$root/$1 first=0 was=inactive version
  [[ -f $dir/VERSION ]] || first=1
  version=$(<"$dir/.new/VERSION")

  if ((use_service)); then
    was=$(service_state "$part")
    stop_service "$part"
  fi
  # Stays until the new version passed its check, so that an interrupted run is checked by the next one.
  if ((use_service)) && ((!first)) && [[ $was != inactive ]]; then : >"$root/.health-pending-$part"; fi
  swap_part "$part" .new
  rmdir -- "$dir/.new"
  if [[ ! -f $dir/.previous/VERSION ]]; then discard "$dir/.previous"; fi
  write_marker "$root/.last-update" "$update_id"
  configure_part "$part"
  log "$part: installed $version"

  ((use_service)) || return 0
  if ((first)); then
    stopped_unit=
    [[ $was == inactive ]] || log "$part: stopped the previous $(unit_name "$part")"
    if [[ $part != client || $command != client ]]; then
      log "$part: the service is enabled and not started: sudo systemctl start $(unit_name "$part")"
    fi
    return 0
  fi
  [[ $was != inactive ]] || return 0
  verify_part "$part"
}

# Starts the service and returns the part to its previous version when the service does not stay up.
verify_part() {
  local part=$1 dir=$root/$1
  if start_service "$part" && stays_up "$part"; then
    rm -f -- "$root/.health-pending-$part"
    return 0
  fi
  [[ -f $dir/.previous/VERSION ]] ||
    die "$part: the service does not stay up and there is no previous version"
  echo "$part: the service does not stay up, rolling back" >&2
  stop_service "$part"
  restore_previous "$part"
  rm -f -- "$root/.health-pending-$part"
  install_unit "$part"
  start_service "$part" || true
  die "$part: rolled back to $(<"$dir/VERSION"). Log: journalctl -u $(unit_name "$part")"
}

rollback_part() {
  local part=$1 dir=$root/$1 was=inactive
  if ((use_service)); then
    was=$(service_state "$part")
    stop_service "$part"
  fi
  restore_previous "$part"
  rm -f -- "$root/.health-pending-$part"
  configure_part "$part"
  log "$part: restored $(<"$dir/VERSION")"
  if [[ $was != inactive ]] && ! { start_service "$part" && stays_up "$part"; }; then
    echo "$part: the service does not stay up: journalctl -u $(unit_name "$part")" >&2
    rollback_failed=1
  fi
  stopped_unit=
}

install_self() {
  mkdir -p -- "$bin_dir"
  cp -- "$work/install.sh" "$bin_dir/led-update.tmp"
  chmod 755 "$bin_dir/led-update.tmp"
  sync
  mv -f -- "$bin_dir/led-update.tmp" "$bin_dir/led-update"
}

find_boot_config() {
  local file
  if [[ -n ${LED_BOOT_CONFIG:-} ]]; then
    echo "$LED_BOOT_CONFIG"
    return 0
  fi
  for file in /boot/firmware/config.txt /boot/config.txt; do
    if [[ -f $file ]]; then
      echo "$file"
      return 0
    fi
  done
  return 1
}

drop_tmp() {
  if [[ -n $boot_tmp ]]; then rm -f -- "$boot_tmp"; fi
  boot_tmp=
}

# The boot functions below run inside conditions at times, where set -e is off: check every command.
# Return codes: 0 changed, 1 no change, 2 error (nothing was moved into place).
# Moves the temp file $2 over $1 with the owner and mode of $1. A FAT boot partition may refuse both.
commit_temp() {
  if [[ -e $1 ]]; then
    chmod --reference="$1" -- "$2" 2>/dev/null || true
    chown --reference="$1" -- "$2" 2>/dev/null || true
  else
    chmod 644 -- "$2" || {
      drop_tmp
      return 2
    }
  fi
  sync || true
  if ! mv -f -- "$2" "$1"; then
    drop_tmp
    return 2
  fi
  boot_tmp=
  sync || true
  return 0
}

# The backup is written beside the original and renamed, so a half-written one never has the final name.
make_backup() {
  local cfg=$1 backup=$1.led-backup
  [[ ! -s $backup ]] || return 0
  [[ -s $cfg ]] || return 2
  boot_tmp=$(mktemp "$backup.XXXXXX") || return 2
  if ! cp -- "$cfg" "$boot_tmp" || ! cmp -s -- "$cfg" "$boot_tmp"; then
    drop_tmp
    return 2
  fi
  sync || true
  if ! mv -f -- "$boot_tmp" "$backup"; then
    drop_tmp
    return 2
  fi
  boot_tmp=
  sync || true
  return 0
}

# Only lines before the first section and inside [all] count. A line in [pi4] applies to that board alone,
# so dtparam=audio=off there does not free the pin and dtparam=audio=on there is left alone.
# LC_ALL=C makes a BOM match by bytes. BINMODE keeps the carriage returns with an awk built for Windows. With emit=0 it prints "<mode> <bytes of replaced lines>", with emit=1 the new file. Line endings and a BOM stay.
# shellcheck disable=SC2016 # awk program text, the $ belong to awk
audio_awk='
BEGIN { bom = "\357\273\277"; eff = 1 }
{
  line = $0; cr = ""; pre = ""
  if (line ~ /\r$/) { cr = "\r"; sub(/\r$/, "", line); crlf = 1 }
  if (NR == 1 && substr(line, 1, 3) == bom) { pre = bom; line = substr(line, 4) }
  if (line ~ /^[ \t]*\[[^]]*\][ \t]*(#.*)?$/) {
    name = line; sub(/^[ \t]*\[/, "", name); sub(/\].*$/, "", name)
    last = name; sections = 1; eff = (name == "all")
  }
  if (eff && line ~ /^[ \t]*dtparam=audio=on[ \t]*$/) {
    replaced++; lost += length($0)
    if (emit) print pre "dtparam=audio=off" cr
    next
  }
  if (eff && line ~ /^[ \t]*dtparam=audio=off[ \t]*$/) off = 1
  if (emit) print $0
}
END {
  if (replaced) mode = "replace"; else if (off) mode = "none"; else mode = "append"
  if (!emit) { print mode, lost + 0; exit }
  if (mode == "append") {
    nl = crlf ? "\r\n" : "\n"
    if (sections && last != "all") printf "[all]%s", nl
    printf "dtparam=audio=off%s", nl
  }
}'

set_audio_off() {
  local cfg=$1 status mode lost old_n new_n old_size new_size
  [[ -s $cfg ]] || return 2
  status=$(LC_ALL=C awk -v BINMODE=3 -v emit=0 "$audio_awk" "$cfg") || return 2
  read -r mode lost <<<"$status"
  case $mode in
    none) return 1 ;;
    replace | append) ;;
    *) return 2 ;;
  esac
  [[ $lost =~ ^[0-9]+$ ]] || return 2
  make_backup "$cfg" || return 2
  boot_tmp=$(mktemp "$cfg.XXXXXX") || return 2
  if ! LC_ALL=C awk -v BINMODE=3 -v emit=1 "$audio_awk" "$cfg" >"$boot_tmp"; then
    drop_tmp
    return 2
  fi
  old_n=$(grep -c '' "$cfg") || old_n=0
  new_n=$(grep -c '' "$boot_tmp") || new_n=0
  old_size=$(wc -c <"$cfg") || old_size=0
  new_size=$(wc -c <"$boot_tmp") || new_size=0
  old_size=$((old_size))
  new_size=$((new_size))
  if [[ $mode == replace ]]; then
    ((new_n == old_n && new_size >= old_size - lost)) || {
      drop_tmp
      return 2
    }
  else
    ((new_n >= old_n + 1 && new_n <= old_n + 2 && new_size > old_size)) || {
      drop_tmp
      return 2
    }
  fi
  if ! grep -q 'dtparam=audio=off' "$boot_tmp"; then
    drop_tmp
    return 2
  fi
  commit_temp "$cfg" "$boot_tmp" || return 2
  return 0
}

set_audio_blacklist() {
  local conf=$modprobe_dir/snd-blacklist.conf old_size=0 new_size
  if grep -Eqs '^[[:space:]]*blacklist[[:space:]]+snd_bcm2835[[:space:]]*$' "$conf"; then return 1; fi
  mkdir -p -- "$modprobe_dir" || return 2
  boot_tmp=$(mktemp "$conf.XXXXXX") || return 2
  if [[ -f $conf ]]; then
    old_size=$(wc -c <"$conf") || old_size=0
    old_size=$((old_size))
    if ! cat -- "$conf" >"$boot_tmp"; then
      drop_tmp
      return 2
    fi
    if [[ -n $(tail -c 1 "$conf") ]] && ! echo >>"$boot_tmp"; then
      drop_tmp
      return 2
    fi
  fi
  if ! echo "blacklist snd_bcm2835" >>"$boot_tmp"; then
    drop_tmp
    return 2
  fi
  new_size=$(wc -c <"$boot_tmp") || new_size=0
  new_size=$((new_size))
  if ((new_size <= old_size)) || ! grep -qx 'blacklist snd_bcm2835' "$boot_tmp"; then
    drop_tmp
    return 2
  fi
  commit_temp "$conf" "$boot_tmp" || return 2
  return 0
}

boot_warn() {
  boot_failed=1
  {
    echo "WARNING: $1"
    echo "WARNING: By hand: put the line dtparam=audio=off in $2 and the line blacklist snd_bcm2835 in $modprobe_dir/snd-blacklist.conf, then run: sudo reboot"
  } >&2
}

audio_module_loaded() {
  [[ -r $proc_modules ]] && grep -q '^snd_bcm2835[[:space:]]' "$proc_modules"
}

# Frees GPIO 18 from the audio output. Runs last, so a failed install never leaves it half done.
# An error here is a warning: the install stays, but nothing starts and nothing reboots.
prepare_boot() {
  local cfg changed=0 rc
  cfg=$(find_boot_config) || cfg=
  if [[ -z $cfg || ! -f $cfg ]]; then
    log "client: no boot config found, so the audio output is not changed. On a Raspberry Pi, GPIO 18 needs dtparam=audio=off."
    return 0
  fi
  if [[ -L $cfg ]]; then
    boot_warn "$cfg is a symlink, so the boot settings were not changed" "$cfg"
    return 0
  fi
  rc=0
  set_audio_off "$cfg" || rc=$?
  case $rc in
    0) changed=1 ;;
    1) ;;
    *)
      boot_warn "cannot change $cfg safely, so the boot settings were not changed" "$cfg"
      return 0
      ;;
  esac
  rc=0
  set_audio_blacklist || rc=$?
  case $rc in
    0) changed=1 ;;
    1) ;;
    *)
      if ((changed)); then reboot_needed=1; fi
      boot_warn "cannot write $modprobe_dir/snd-blacklist.conf, so the audio module is not blacklisted" "$cfg"
      return 0
      ;;
  esac
  if ((changed)); then
    reboot_needed=1
    log "client: turned the audio output off to free GPIO 18 (dtparam=audio=off in $cfg, backup $cfg.led-backup)"
    log "client: this follows general rpi_ws281x guidance and is not tested on hardware"
  elif audio_module_loaded; then
    reboot_needed=1
    log "client: the audio setting is in place, but the audio module is still loaded. It needs a reboot."
  else
    log "client: the audio output is already off, no change"
  fi
}

# Prints 1 when config.json has a server address other than the template's.
server_address_changed() {
  "$(config_python)" -I - "$root/client/config.json" "$root/client/config_structure.json" 2>/dev/null <<'PY'
import json, sys

def address(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)["websocket"]["server_address"]

print(int(address(sys.argv[1]) != address(sys.argv[2])))
PY
}

client_server_known() {
  local answer
  [[ ! -v opt[server] ]] || return 0
  answer=$(server_address_changed) || return 1
  [[ $answer == 1 ]]
}

finish_client() {
  local unit state need_start=0 known=0 config=$root/client/config.json
  unit=$(unit_name client)
  if ((prepare_system)); then prepare_boot; fi
  if ((boot_failed)); then
    echo "client: the boot settings are not in place, so the service is not started and the system is not rebooted." >&2
    echo "client: fix the boot settings as described above, then run this command again." >&2
    return 1
  fi
  if client_server_known; then known=1; fi
  state=$(service_state client)
  if ((reboot_needed)); then
    log "client: the boot settings take effect after a reboot."
    if [[ -v opt[reboot] ]] && ((!known)); then
      log "client: not rebooting: no server address is set. Set websocket.server_address in $config, then run: sudo reboot"
    elif [[ -v opt[reboot] ]]; then
      log "client: rebooting now. The service starts after the reboot."
      sync
      "${reboot_cmd[@]}" || die "cannot reboot. Run: sudo reboot"
    else
      log "reboot now: sudo reboot"
    fi
    if ((!known)); then
      log "client: no server address is set. After a reboot the client connects to the template address until you set websocket.server_address in $config."
    fi
    return 0
  fi
  case $state in
    active)
      if ((restart_hinted)); then
        log "client: log: journalctl -u $unit -f"
      else
        log "client: the service runs. Log: journalctl -u $unit -f"
      fi
      return 0
      ;;
    inactive | failed) need_start=1 ;;
  esac
  if ((need_start && !known)); then
    log "client: the service is enabled and not started, because no server address is set."
    log "client: set websocket.server_address in $config, then: sudo systemctl start $unit"
    log "client: after a reboot the client connects to the template address until it is set."
    return 0
  fi
  # A unit that hit its start limit refuses to start until the failed state is cleared.
  if [[ $state == failed ]]; then "$systemctl" reset-failed "$unit" || true; fi
  if { ((!need_start)) || start_service client; } && stays_up client; then
    log "client: the service runs. Log: journalctl -u $unit -f"
    return 0
  fi
  echo "client: the service does not stay up. Last log lines:" >&2
  "$journalctl" -u "$unit" -n 20 --no-pager >&2 || true
  die "client: the service failed to start. The install stays in place. Log: journalctl -u $unit"
}

# shellcheck disable=SC2317,SC2329 # run by the EXIT trap
cleanup() {
  local status=$? part dir
  trap - EXIT
  set +e
  if [[ -n $boot_tmp ]]; then rm -f -- "$boot_tmp"; fi
  # Without the lock, a pending swap belongs to another run.
  for part in "${all_parts[@]}"; do
    if [[ -n $locked ]] && needs_recovery "$part"; then
      (
        set -e
        recover_part "$part"
      )
    fi
  done
  if [[ -n $stopped_unit ]]; then "$systemctl" start "$stopped_unit"; fi
  for dir in "${staged_dirs[@]}"; do
    if [[ -d $dir && ! -f ${dir%/.new}/.swap-in ]]; then (remove_tree "$dir"); fi
  done
  if [[ -n $work ]]; then (remove_tree "$work"); fi
  for dir in "${created_dirs[@]}"; do rmdir -- "$dir" 2>/dev/null; done
  if [[ -n $created_root ]]; then
    rm -f -- "$root/.lock"
    rmdir -- "$root" 2>/dev/null
  fi
  exit "$status"
}

lock() {
  command -v flock >/dev/null 2>&1 || return 0
  exec 9>"$root/.lock"
  flock "$@" 9 || die "another install or update is running"
}

main() {
  local part action=update
  rollback_failed=0
  command=
  requested=

  while (($#)); do
    case $1 in
      client | server)
        [[ -z $command ]] || die "name one part"
        command=$1
        ;;
      --version)
        [[ $# -ge 2 ]] || die "--version needs a value"
        requested=$2
        shift
        ;;
      --rollback) action=rollback ;;
      --recover) action=recover ;;
      --strip-command) action=strip-command ;;
      --no-service) use_service=0 ;;
      --server) option_value server "$@"; shift ;;
      --server-port) option_value port "$@"; shift ;;
      --key) option_value key "$@"; shift ;;
      --leds) option_value leds "$@"; shift ;;
      --pin) option_value pin "$@"; shift ;;
      --name) option_value name "$@"; shift ;;
      --no-schedule) opt[no_schedule]=1 ;;
      --reboot) opt[reboot]=1 ;;
      --no-system) opt[no_system]=1 ;;
      -h | --help)
        usage
        return 0
        ;;
      *)
        usage >&2
        die "unknown argument: $1"
        ;;
    esac
    shift
  done

  if [[ -n $requested ]]; then
    [[ $requested =~ ^v?[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]] || die "invalid version: $requested"
    requested=v${requested#v}
  fi
  if ((${#opt[@]})) && [[ $command != client || $action != update ]]; then
    die "the client options only work with: install.sh client"
  fi
  if [[ -v opt[name] ]] && ((!use_service)); then die "--name needs the service, remove --no-service"; fi
  [[ $action == update || -z $command$requested ]] || die "--$action takes no part and no version"
  if [[ $command == client && $action == update && ! -v opt[no_system] ]] && ((use_service)); then
    prepare_system=1
  fi
  check_path LED_ROOT "$root"
  check_path LED_BIN_DIR "$bin_dir"
  [[ $health_seconds =~ ^[0-9]+$ ]] || die "LED_HEALTH_SECONDS must be a number"

  if [[ $action == recover ]]; then
    protect_config_on_start
    ensure_server_key || true
  fi
  # The units run this on every start, so the normal case must not need the lock.
  if [[ $action == recover ]] && ! needs_recovery client && ! needs_recovery server; then
    return 0
  fi
  [[ $EUID -eq 0 || -n ${LED_ROOT:-} ]] || die "run this with sudo"
  if [[ $command == client && $action == update ]]; then prepare_client_options; fi
  if [[ $action == strip-command ]]; then
    [[ -f $root/server/VERSION ]] || die "no server is installed in $root"
    ensure_server_key
    print_strip_command || die "cannot read $root/server/config.json"
    return 0
  fi

  trap cleanup EXIT
  trap 'exit 1' HUP INT TERM
  if [[ ! -d $root ]]; then
    mkdir -p -- "$root"
    created_root=1
  fi
  # A unit starting during an update waits for it, then looks for markers again.
  if [[ $action == recover ]]; then lock -w 60; else lock -n; fi
  locked=1
  for part in "${all_parts[@]}"; do
    [[ ! -L $root/$part ]] || die "$root/$part is a symlink"
    if needs_recovery "$part"; then recover_part "$part"; fi
  done
  [[ $action != recover ]] || return 0

  # A killed run cannot clean up after itself.
  for part in "$root"/.tmp.* "$root"/{client,server}/{.new,*.trash,.*.trash} "$root"/client/.config.json.*; do
    if [[ -e $part ]]; then remove_tree "$part"; fi
  done

  local -a parts=() changed=()
  if [[ -n $command ]]; then
    parts=("$command")
  else
    for part in "${all_parts[@]}"; do
      if [[ -f $root/$part/VERSION ]]; then parts+=("$part"); fi
    done
    ((${#parts[@]})) || die "nothing is installed in $root. Use: sudo bash install.sh client|server"
  fi

  if [[ $action == rollback ]]; then
    local last
    last=$(last_update)
    for part in "${parts[@]}"; do
      if [[ -f $root/$part/.previous/VERSION && $(read_id "$root/$part/.update-id") == "$last" ]]; then
        changed+=("$part")
      fi
    done
    ((${#changed[@]})) || die "there is no previous version to restore"
    if [[ " ${changed[*]} " == *" server "* ]]; then
      check_server_config
      ensure_server_user
    fi
    for part in "${changed[@]}"; do rollback_part "$part"; done
    ((!rollback_failed)) || die "restored, but not every service is up"
    return 0
  fi

  if [[ " ${parts[*]} " == *" server "* ]]; then check_server_config; fi

  work=$(mktemp -d "$root/.tmp.XXXXXX")
  local download_url=$release_base/latest/download
  [[ -z $requested ]] || download_url=$release_base/download/$requested
  fetch "$download_url/SHA256SUMS" "$work/SHA256SUMS"
  fetch_asset install.sh

  local -a current=()
  update_id=$(($(last_update) + 1))
  for part in "${parts[@]}"; do
    stage_part "$part"
    if ((is_current)); then current+=("$part"); else changed+=("$part"); fi
  done

  if [[ $command == client ]]; then check_client_config; fi
  if [[ " ${parts[*]} " == *" server "* ]]; then ensure_server_user; fi
  install_self
  for part in "${current[@]}"; do
    configure_part "$part"
    if ((use_service)) && [[ -e $root/.health-pending-$part ]]; then
      log "$part: the last update ended before its check, checking $(<"$root/$part/VERSION") now"
      verify_part "$part"
    fi
  done
  for part in "${changed[@]}"; do apply_part "$part"; done
  created_dirs=()
  created_root=
  if [[ $command == client ]] && ((use_service)); then finish_client; fi
  if [[ $command == server ]]; then
    print_strip_command || log "server: show the command for your strips with: sudo led-update --strip-command"
  elif [[ " ${changed[*]} " == *" server "* ]]; then
    log "server: strips need the key of this server. Show the command for them: sudo led-update --strip-command"
  fi
}

main "$@"
exit
