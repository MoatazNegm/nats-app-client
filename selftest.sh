#!/bin/bash
# selftest.sh (client): proves that this install works. Part 1 needs no broker (throwaway directory and key).
# Part 2, with the broker and master skills beside this one: the whole quick-start end to end in the lab.
cd "$(dirname "$0")" && . scripts/common.sh
need QNX_HOME
st="$QNX_HOME/selftest-client-$$"
# However this self-test ends (its last line, Ctrl-C, a TERM from a time limit, a closed terminal): the throwaway directory of part 1
# is removed here; the end-to-end part cleans up after itself (lab/e2e.sh stops what it started and
# removes its directory and lab-only keys). A stopped self-test ends with exit code 130 (INT), 143 (TERM) or 129 (HUP).
cleanup() { trap '' INT TERM HUP; rm -rf "$st"; }
trap cleanup EXIT; trap 'exit 130' INT; trap 'exit 143' TERM; trap 'exit 129' HUP
# Part 0: SKILL.md is a skill a harness takes (front matter; description at most 1024 characters). Needs nothing.
if "$PY" scripts/skill_md_check.py; then ok "SKILL.md front matter fits the skill format"; else bad "SKILL.md front matter (lines above)"; fi
if "$PY" tools/client_selftest.py --dir "$st"; then ok "client self-test (no broker needed)"; else bad "client self-test (lines above)"; fi
rm -rf "$st"
if [ -x ../nats-role-broker/lab/e2e.sh ] && [ -d ../nats-role-master/tools ] && [ "$1" != "--alone" ]; then
  if QNX_PYLIB="$QNX_PYLIB" ../nats-role-broker/lab/e2e.sh; then ok "end-to-end quick-start of the three skills"; else bad "end-to-end quick-start (lines above)"; fi
fi
finish selftest
