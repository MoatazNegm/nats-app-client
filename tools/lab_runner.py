#!/usr/bin/env python3
"""lab_runner (app, LAB ONLY): the sample runner with its lab switches read from files in the client's state
directory at the moment a task starts. A lab can so make a client slow (busy for N seconds) or change its
outcome WITHOUT a restart:
  $QNX_STATE_DIR/lab-sleep     seconds one task takes (a number)
  $QNX_STATE_DIR/lab-outcome   pass | fail | blocked | error
A missing file leaves the environment value (QNX_LAB_SLEEP, QNX_LAB_OUTCOME) or the default. Use in config.env:
  QNX_RUNNER="python3 /path/to/client/tools/lab_runner.py" """
import os, runpy, sys
here = os.path.dirname(os.path.abspath(__file__))
state = os.environ.get("QNX_STATE_DIR", "")
for name, var in (("lab-sleep", "QNX_LAB_SLEEP"), ("lab-outcome", "QNX_LAB_OUTCOME")):
    try:
        v = open(os.path.join(state, name)).read().strip()
        if v:
            os.environ[var] = v
    except OSError:
        pass
runpy.run_path(os.path.join(here, "sample_runner.py"), run_name="__main__")
