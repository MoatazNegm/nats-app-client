#!/usr/bin/env python3
"""sample_runner: a lab runner for client.py (--runner "python3 sample_runner.py").

It shows the runner contract: called as CMD <task_dir>; reads <task_dir>/task.json and files/;
may call the session instance through $QNX_BRIDGE_URL; writes <task_dir>/result.json with CODED
fields only: {"outcome": pass|fail|blocked|error, "steps": [{"n": 1, "r": "ok"}], "findings": [...]}.
A task with code (a temp git repo): the repository is $QNX_REPO_DIR (a git work tree at the task's commit).
Whatever the runner changes there (edits, new files, commits) goes back to the master as one patch. This
sample adds one line to QNX_SAMPLE_CHANGE.md so that the way back can be seen.
Lab switches (environment): QNX_LAB_OUTCOME, QNX_LAB_SLEEP (seconds), QNX_LAB_FREE_TEXT=1, and for a task
with code QNX_LAB_EDIT="FILE=TEXT" (append TEXT to FILE instead), QNX_LAB_NO_EDIT=1 (change nothing),
QNX_LAB_BIG=N (also write N random bytes to qnx-big.bin)."""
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
repo = os.environ.get("QNX_REPO_DIR")
if repo and not os.environ.get("QNX_LAB_NO_EDIT"):
    name, _, text = os.environ.get("QNX_LAB_EDIT", "QNX_SAMPLE_CHANGE.md=changed by the sample runner for task " + task["task_id"]).partition("=")
    os.makedirs(os.path.dirname(os.path.join(repo, name)) or repo, exist_ok=True)
    with open(os.path.join(repo, name), "a") as f:
        f.write(text + "\n")
    if os.environ.get("QNX_LAB_BIG"):
        with open(os.path.join(repo, "qnx-big.bin"), "wb") as f:
            f.write(os.urandom(int(os.environ["QNX_LAB_BIG"])))
    steps.append({"n": len(steps) + 1, "r": "repo_changed"})
out = {"outcome": os.environ.get("QNX_LAB_OUTCOME", "pass"), "steps": steps, "findings": findings}
if os.environ.get("QNX_LAB_FREE_TEXT"):
    out["findings"] = [{"code": "this is free text, which a result must never carry"}]
json.dump(out, open(os.path.join(d, "result.json"), "w"))
