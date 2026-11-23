#!/usr/bin/env python3
"""sample_runner: a lab runner for client.py (--runner "python3 sample_runner.py").

It shows the runner contract: called as CMD <task_dir>; reads <task_dir>/task.json and files/;
may call the session instance through $QNX_BRIDGE_URL; writes <task_dir>/result.json with CODED
fields only: {"outcome": pass|fail|blocked|error, "steps": [{"n": 1, "r": "ok"}], "findings": [...]}.
Lab switches (environment): QNX_LAB_OUTCOME, QNX_LAB_SLEEP (seconds), QNX_LAB_FREE_TEXT=1."""
import json, os, sys, time, urllib.request
d = sys.argv[1]
task = json.load(open(os.path.join(d, "task.json")))
time.sleep(float(os.environ.get("QNX_LAB_SLEEP", "0")))
steps = [{"n": i + 1, "r": "ok"} for i, f in enumerate(sorted(os.listdir(os.path.join(d, "files"))))]
findings = []
url = os.environ.get("QNX_BRIDGE_URL")
if url:
    try:
        with urllib.request.urlopen(url + "/health", timeout=20) as r:
            steps.append({"n": len(steps) + 1, "r": "http_%d" % r.status})
    except Exception as e:
        steps.append({"n": len(steps) + 1, "r": "bridge_error"})
        findings.append({"code": "bridge_error", "step": len(steps), "sev": 2})
out = {"outcome": os.environ.get("QNX_LAB_OUTCOME", "pass"), "steps": steps, "findings": findings}
if os.environ.get("QNX_LAB_FREE_TEXT"):
    out["findings"] = [{"code": "this is free text, which a result must never carry"}]
json.dump(out, open(os.path.join(d, "result.json"), "w"))
