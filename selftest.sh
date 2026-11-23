#!/bin/bash
# selftest.sh (client): proves that this install works. Part 1 needs no broker (throwaway directory and key).
# Part 2, with the broker and master skills beside this one: the whole quick-start end to end in the lab.
cd "$(dirname "$0")" && . scripts/common.sh
need QNX_HOME
st="$QNX_HOME/selftest-client-$$"
if "$PY" tools/client_selftest.py --dir "$st"; then ok "client self-test (no broker needed)"; else bad "client self-test (lines above)"; fi
rm -rf "$st"
if [ -x ../nats-role-broker/lab/e2e.sh ] && [ -d ../nats-role-master/tools ] && [ "$1" != "--alone" ]; then
  if QNX_PYLIB="$QNX_PYLIB" ../nats-role-broker/lab/e2e.sh; then ok "end-to-end quick-start of the three skills"; else bad "end-to-end quick-start (lines above)"; fi
fi
finish selftest
