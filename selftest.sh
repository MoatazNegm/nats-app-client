#!/bin/bash
# selftest.sh (client app): proves that this install works. It needs no broker (throwaway directory and key).
# The whole chain end to end (master, broker, two clients) is proven by the container lab: ../lab-up.sh, ../sheets/run_sheets.py.
cd "$(dirname "$0")" && . scripts/common.sh
need QNX_HOME
st="$QNX_HOME/selftest-client-$$"
if "$PY" tools/client_selftest.py --dir "$st"; then ok "client self-test (no broker needed)"; else bad "client self-test (lines above)"; fi
rm -rf "$st"
finish selftest
