#!/usr/bin/env python3
"""lab_runner (app, LAB ONLY): the sample runner with its lab switches read from files in the client's state
directory at the moment a task starts. A lab can so make a client slow (busy for N seconds), change its
outcome or what it changes in a task's temp git repo WITHOUT a restart:
  $QNX_STATE_DIR/lab-sleep     seconds one task takes (a number)
  $QNX_STATE_DIR/lab-outcome   pass | fail | blocked | error
  $QNX_STATE_DIR/lab-edit      FILE=TEXT: append TEXT to FILE of the task's repo (default: QNX_SAMPLE_CHANGE.md)
  $QNX_STATE_DIR/lab-no-edit   (any content) change nothing in the repo
  $QNX_STATE_DIR/lab-big       N: also write N random bytes to qnx-big.bin in the repo
  $QNX_STATE_DIR/lab-link      NAME: also make a symbolic link NAME -> /etc/hostname in the repo
A missing file leaves the environment value (QNX_LAB_SLEEP, QNX_LAB_OUTCOME, QNX_LAB_EDIT, QNX_LAB_NO_EDIT,
QNX_LAB_BIG) or the default. The runner gets a MINIMAL environment (client.py, RUNNER_ENV): the lab names
QNX_STATE_DIR in QNX_RUNNER_ENV so that this runner finds its switch files. Use in config.env:
  QNX_RUNNER="python3 /path/to/client/tools/lab_runner.py"
  QNX_RUNNER_ENV=QNX_STATE_DIR"""
import os, runpy, sys
here = os.path.dirname(os.path.abspath(__file__))
state = os.environ.get("QNX_STATE_DIR", "")

def switch(name):
    try:
        return open(os.path.join(state, name)).read().strip()
    except OSError:
        return None

for name, var in (("lab-sleep", "QNX_LAB_SLEEP"), ("lab-outcome", "QNX_LAB_OUTCOME"), ("lab-edit", "QNX_LAB_EDIT"),
                  ("lab-no-edit", "QNX_LAB_NO_EDIT"), ("lab-big", "QNX_LAB_BIG")):
    v = switch(name)
    if v:
        os.environ[var] = v
runpy.run_path(os.path.join(here, "sample_runner.py"), run_name="__main__")
link, repo = switch("lab-link"), os.environ.get("QNX_REPO_DIR")
if link and repo and "/" not in link and not link.startswith("."):
    os.symlink("/etc/hostname", os.path.join(repo, link))
