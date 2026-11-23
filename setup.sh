#!/bin/bash
# setup.sh (client): checks the key file from the user, makes the state directory and proves the connection
# (authority pinned, key accepted by the broker). It makes NO key: the key file comes from the user.
cd "$(dirname "$0")" && . scripts/common.sh
need QNX_KEY_FILE QNX_STATE_DIR QNX_CAPS
rel=(); [ "$QNX_NO_RELEASE_CHECK" = "1" ] && rel=(--no-release-check)
if [ ! -f "$QNX_KEY_FILE" ]; then bad "no key file at $QNX_KEY_FILE (it comes from the user; set QNX_KEY_FILE)"; finish setup; fi
if [ "$(stat -c %a "$QNX_KEY_FILE")" = "600" ]; then ok "the key file is mode 600"; else bad "the key file must be mode 600: chmod 600 $QNX_KEY_FILE"; finish setup; fi
mkdir -p "$QNX_STATE_DIR" && chmod 700 "$QNX_STATE_DIR"
ns true || { FAILED=1; finish setup; }
if out="$(ns "$PY" tools/client.py check --key-file "$QNX_KEY_FILE" "${rel[@]}" 2>&1)"; then ok "$out"
else
  case "$out" in
    *uthorization*) bad "$out -> the broker answered and refuses this key: is its PUBLIC key in the master's list, and was the list sent (master: ./tool.sh master_keylist.py show / send)?" ;;
    *ModuleNotFoundError*) bad "the python libraries are missing -> run ./install.sh (QNX_PYLIB=$QNX_PYLIB)" ;;
    *cannot\ connect*)
      if [ -z "$QNX_NS_PID_FILE" ] && grep -Eq '"lab": ?true' "$QNX_KEY_FILE"; then
        bad "$out -> this is a LAB key file and QNX_NS_PID_FILE is empty: the lab broker listens only inside its own network namespace. Set QNX_NS_PID_FILE=<the lab broker's directory>/nats.pid in $CONF and run ./setup.sh again"
      else
        bad "$out -> the broker was not reached at all: is it running (broker: ./run.sh status) and is the address in the key file right? (a key that is not listed gives 'Authorization Violation' instead)"
      fi ;;
    *) bad "$out" ;;
  esac
fi
finish setup
