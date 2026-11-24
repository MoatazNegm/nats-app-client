#!/bin/bash
# check.sh (client): health check. Prints one PASS/FAIL line per point and RESULT.
cd "$(dirname "$0")" && . scripts/common.sh
need QNX_KEY_FILE QNX_STATE_DIR
args=(--key-file "$QNX_KEY_FILE" --state-dir "$QNX_STATE_DIR"); [ "$QNX_NO_RELEASE_CHECK" = "1" ] && args+=(--no-release-check)
args+=(--runner-env "${QNX_RUNNER_ENV:-}" --token-file "${QNX_GIT_TOKEN_FILE:-}")
# Lab: a client that runs keeps the network namespace of its start; one that sits in a namespace that is gone is named.
same_ns "$QNX_STATE_DIR/client.pid" || args+=(--ns-gone)
nsp=""; [ -n "$QNX_NS_PID_FILE" ] && nsp="$(pid_of "$QNX_NS_PID_FILE")"
if [ -n "$nsp" ]; then
  nsenter -t "$nsp" -n "$PY" tools/client_check.py "${args[@]}"
else
  "$PY" tools/client_check.py "${args[@]}"
fi
