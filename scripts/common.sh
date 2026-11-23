# Sourced by the entry scripts of a QNX role skill (same file in the three skills).
# Reads config.env (or the file named in $QNX_CONFIG), gives PASS/FAIL helpers and the lab namespace helper.
SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONF="${QNX_CONFIG:-$SKILL_DIR/config.env}"
# (app) a relative QNX_CONFIG is read from the directory the command was given in (the entry scripts cd to their own first)
case "$CONF" in /*) ;; *) [ -f "$CONF" ] || { [ -n "$OLDPWD" ] && [ -f "$OLDPWD/$CONF" ] && CONF="$OLDPWD/$CONF"; } ;; esac
if [ ! -f "$CONF" ]; then
  echo "FAIL: no config file $CONF (copy config.env.example to config.env and fill the named values)"
  exit 2
fi
set -a
. "$CONF"
set +a
export QNX_PYLIB PYTHONDONTWRITEBYTECODE=1
PY="${QNX_PYTHON:-python3}"
FAILED=""
ok()  { echo "PASS: $*"; }
bad() { echo "FAIL: $*"; FAILED=1; }
need() {
  local v
  for v in "$@"; do
    if [ -z "${!v}" ]; then echo "FAIL: config value $v is empty in $CONF"; exit 2; fi
  done
}
# "Runs" = the pid file names THIS install's own process: the same number, the same start time (when the
# file names one) and an argument that is the directory of the pid file. ONE test for the three skills
# (tools/qnx_common.py pid_running). A pid file left behind by a crash or a host reboot whose number now
# belongs to another process counts as stopped: it is never signalled and its namespace is never entered.
pid_of() { "$PY" "$SKILL_DIR/tools/qnx_common.py" pid "$1" 2>/dev/null; }
alive() { pid_of "$1" >/dev/null; }
# One install, one process: dispatcher, master service, client and the lab namespace holder hold an exclusive lock
# for their whole life (NAME.lock beside NAME.pid; tools/qnx_common.py single_instance). A second one is refused
# by the lock, also when two starts come at the same moment. The lock ends with its process (kill -9 and a
# reboot too): no script removes a lock file, ever. holder_of FILE (FILE = the pid file) prints "PID START_ID"
# of the process that holds the lock, "? -" for a holder that cannot be named; exit code 1 when nobody holds it.
# runs FILE: the pid file names this install's process OR the lock is held (a process that is still starting,
# or one whose pid file was removed).
holder_of() { "$PY" "$SKILL_DIR/tools/qnx_common.py" lock "$1" 2>/dev/null; }
runs() { alive "$1" || holder_of "$1" >/dev/null; }
# stop_pid FILE [TENTHS]: TERM to the process the pid file names (only if it passes the test), wait, remove the
# file; then the same for a process that holds the lock of that pid file without being named by it.
stop_pid() {
  local p h k i
  p="$(pid_of "$1")"
  if [ -n "$p" ]; then kill "$p" 2>/dev/null; for i in $(seq 1 "${2:-80}"); do alive "$1" || break; sleep 0.1; done; fi
  if alive "$1"; then return 1; fi
  rm -f "$1"
  k="$p"
  for i in $(seq 1 "${2:-80}"); do
    h="$(holder_of "$1")" || break
    h="${h%% *}"
    if [ "$h" != "?" ] && [ "$h" != "$k" ]; then kill "$h" 2>/dev/null; k="$h"; fi
    sleep 0.1
  done
  if holder_of "$1" >/dev/null; then return 1; fi
  rm -f "$1"
}
# Lab only: run a command inside the lab broker's private network namespace (QNX_NS_PID_FILE = the
# broker's nats.pid). With a broker on a real address QNX_NS_PID_FILE is empty and the command runs as is.
ns() {
  if [ -n "$QNX_NS_PID_FILE" ]; then
    local p
    p="$(pid_of "$QNX_NS_PID_FILE")"
    if [ -z "$p" ]; then
      echo "FAIL: the lab broker is not running (QNX_NS_PID_FILE=$QNX_NS_PID_FILE)"
      return 3
    fi
    nsenter -t "$p" -n "$@"
  else
    "$@"
  fi
}
# Lab only: a service keeps the network namespace it was started in. same_ns FILE says whether the service of
# that pid file sits in the lab broker's PRESENT namespace (true also when there is nothing to compare: no lab,
# service or broker not running). The lab broker keeps one namespace over stop and start; only its
# "./run.sh lab-down" (or a host reboot) ends it, and a service started before that is cut off for good.
same_ns() {
  [ -z "$QNX_NS_PID_FILE" ] && return 0
  local s b
  s="$(pid_of "$1")"; b="$(pid_of "$QNX_NS_PID_FILE")"
  if [ -z "$s" ] || [ -z "$b" ]; then return 0; fi
  [ "$(readlink "/proc/$s/ns/net")" = "$(readlink "/proc/$b/ns/net")" ]
}
NS_GONE="runs in the network namespace of a lab broker that is gone (the lab namespace was made anew): ./run.sh stop, then ./run.sh start"
finish() {
  if [ -z "$FAILED" ]; then echo "RESULT: PASS ($1)"; exit 0; fi
  echo "RESULT: FAIL ($1)"
  exit 1
}
install_pylib() {
  if "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then ok "python 3.9 or newer"; else bad "python 3.9 or newer is needed"; fi
  need QNX_PYLIB
  if ! PYTHONPATH="$QNX_PYLIB" "$PY" -c 'import nats, nkeys, nacl' 2>/dev/null; then
    mkdir -p "$QNX_PYLIB"
    "$PY" -m pip install -q --no-cache-dir --target "$QNX_PYLIB" -r "$SKILL_DIR/requirements.txt" >/dev/null 2>&1
  fi
  if PYTHONPATH="$QNX_PYLIB" "$PY" -c 'import nats, nkeys, nacl' 2>/dev/null; then ok "python libraries (nats-py, nkeys, PyNaCl) in $QNX_PYLIB"; else bad "python libraries could not be installed into $QNX_PYLIB (pip install --target, see requirements.txt)"; fi
}
