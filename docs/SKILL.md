---
name: nats-role-client
description: >
  Run a CLIENT (contributor node) of the QNX three-role NATS architecture (master node, broker, clients): a
  node that connects to the broker with the key file it got from the user, announces what it can do, answers
  the broker's "are you busy?" question, takes tasks, keeps its own queue and sends signed results. Use this
  skill when asked to: start, check or stop a client; connect with a key file; find out why a client is
  refused by the broker (key not in the key list, wrong certificate authority, key file mode, release hash);
  announce capabilities (coded tags such as k1, ui, api, lang.ar, lang.en) and keep the announce repeating
  every 60 seconds; look at the client's own queue (in progress, queued, results not yet acknowledged); write
  or plug in the runner program that works on a task; reach a black-box session instance through the bridge
  (HTTP on loopback, carried as request and reply through the broker); understand why a task or a note was
  refused (master signature, expiry, file hash, replay); or run the client sheets in the lab. The client only
  dials out, pins the broker's certificate authority and the master's public key, and acts on a task only when
  the master's signature on it is valid. It amends the user's existing NATS skills (`nats-instant-module`,
  `nats-http-proxy`; same NATS software). Do NOT use it to make keys (the user makes and sends the key file),
  to change the key list or send tasks (skill `nats-role-master`), to run the broker (skill
  `nats-role-broker`), or for the Smart Pole module mode.
---

# nats-role-client: the client (contributor node) role

Source of truth: `qnlean-contributors-nats-plan.md` section 18 (architecture set by the user on 2026-11-22),
18.10 row "Client". This skill covers exactly that row. The other roles are the skills `nats-role-master`
and `nats-role-broker`, each in its own repository.

## 1. What a client is, in plain words

- A node that **only dials out** to the broker. In the lab it is one of our own agents; later it is a
  contributor's machine.
- It connects with **its key**. The key comes in a **key file made and sent by the user**: the secret seed,
  the broker's address, the certificate authority to pin, the master's public key and the sha256 of the
  client program's release. The client never makes a key.
- A key that is not in the broker's key list is refused entirely. Whether a key is listed is decided by the
  master, not here.
- After connecting it **announces**: coded capability tags, its version, the task ids it still holds, the
  terms hash. It repeats the announce every 60 seconds while connected. Every announce is a NEW signed
  envelope.
- It **answers the busy question** (`{busy, queued}`), **takes a task** when the broker delivers one, checks
  the **master's signature** on it, and puts it into **its own queue** (on its own disk, first in first out,
  one task in progress at a time).
- It **cannot choose a task** and cannot see or reach another client.
- It sends **signed results with coded fields only** (no free text) and keeps the master's signed receipts.

## 2. When to use, when not

Use it to run or debug a client, to write a runner, or to run the client sheets. Do not use it to: make or
list keys; send tasks or key lists; execute a task file (task files are data for the runner to read); send
free text, patches or scripts as a result; open any listening port other than the bridge on loopback.

## Quick start (copy and paste)

An applier needs no knowledge of NATS for this. Every script prints `PASS:` / `FAIL:` lines and ends with
`RESULT: PASS (...)` (exit code 0) or `RESULT: FAIL (...)` (exit code 1; 2 = the config file is wrong).

```
cd nats-role-client
cp config.env.example config.env
# edit config.env, the four values under "values to fill":
#   QNX_HOME, QNX_KEY_FILE (the key file you got from the user, mode 600), QNX_CAPS,
#   QNX_NS_PID_FILE = <the lab broker's directory>/nats.pid   (LAB, the only mode until phase A2: the lab broker
#                     listens only inside its own network namespace; EMPTY for a broker on a real address)
./install.sh        # python libraries; prints this program's release hash
./setup.sh          # checks the key file and proves the connection (authority pinned, key accepted)
./run.sh start      # connect, announce (repeated), busy answers, own queue, signed results
./check.sh          # health check
./run.sh queue      # what is in progress, queued, done
./selftest.sh       # proves the install
```

Expected output (last lines of each):

```
./install.sh    ->  INFO: release hash of this client program: <64 hex>
                    RESULT: PASS (install)
./setup.sh      ->  PASS: the key file is mode 600
                    PASS: connected and accepted: cid XXXXXXXXXXXX at tls://HOST:4222 (authority pinned, master key U.......)
                    RESULT: PASS (setup)
./run.sh start  ->  PASS: the client runs, is connected and registered (pid N)
./check.sh      ->  PASS: the key file is mode 600 / is a valid qnx-client-key/1 file / the client runs /
                    connected to the broker / registered by its announce (N announces so far)
                    RESULT: PASS (check)
./run.sh queue  ->  in progress: -   queued: -   done: 0   results not yet acknowledged: -
./selftest.sh   ->  RESULT: PASS (client self-test, 10 of 10 steps)
                    RESULT: PASS (end to end, 61 of 61 steps)        (only with the broker and master skills beside this one)
                    RESULT: PASS (selftest)
```

**A second client on the same machine** (the double check of the master's quick-start step 7 needs TWO clients
with two different keys). Nothing is copied; a second config file is used with `QNX_CONFIG`:

```
cp config.env client-b.env
# edit client-b.env: QNX_KEY_FILE=<the SECOND key file>, QNX_STATE_DIR=$QNX_HOME/client-b   (both must differ from the first)
QNX_CONFIG=$PWD/client-b.env ./setup.sh
QNX_CONFIG=$PWD/client-b.env ./run.sh start
QNX_CONFIG=$PWD/client-b.env ./check.sh        # and ./run.sh status | queue | stop the same way
```

Expected: the same lines as for the first client, with the second key's cid; the broker's `./run.sh show register`
then lists two clients. Without `QNX_CONFIG` the scripts use `config.env` (the first client).

With `QNX_RUNNER` empty the shipped `tools/sample_runner.py` works on the tasks (it reports each task file as a
step with the code `ok`). Put your own program there when you have one (section 6).

| Entry script | Does | Uses |
|---|---|---|
| `config.env.example` | the few named values to fill, safe defaults for the rest | - |
| `install.sh` | libraries into `$QNX_PYLIB`; prints the release hash | `requirements.txt`, `tools/client.py release-hash` |
| `setup.sh` | key file checks, state directory, connection proof. Makes NO key | `tools/client.py check` |
| `run.sh start|stop|status|queue` | runs the client. One install (one `QNX_STATE_DIR`), one client: it holds the lock `client.lock` for its whole life, a second start starts nothing and says so | `tools/client.py run`, `queue` |
| `check.sh` | health check with the fix after `->` | `tools/client_check.py` |
| `selftest.sh [--alone]` | self-test in a throwaway directory | `tools/client_selftest.py`, broker `lab/e2e.sh` |

Order across the three skills (each step is one command; the lab runs all of it in `nats-role-broker/lab/e2e.sh`):

| # | Where | Command | What it gives |
|---|---|---|---|
| 1 | master | `./install.sh`, `./setup.sh` | the master key; prints `master public key: U...` |
| 2 | broker | put that public key into `config.env`; `./install.sh`, `./setup.sh`, `./run.sh start`, `./check.sh` | a running broker with an empty key list; prints the authority file to pin |
| 3 | master | `./setup.sh` again (stores the authority), `./run.sh start`, `./check.sh` | the master service; the master is accepted with an empty list |
| 4 | the user | master skill, once per client (TWO clients for the double check of step 7): `./tool.sh user_keytool.py new --out FILE --broker-url tls://HOST:4222 --ca-cert CA --master-public-key U...` (lab: add `--lab`, FILE under `/home/qnx/lab-keys/`) | one key file per client (mode 600); prints `public key: U...` and `cid: ...`, never the seed |
| 5 | master | `./tool.sh master_keylist.py add U...`, `./tool.sh master_keylist.py send` | the key is acceptable |
| 6 | client | once per client (two clients: two config files, the second used with `QNX_CONFIG=FILE`): key file path into the config; `./install.sh`, `./setup.sh`, `./run.sh start`, `./check.sh` | two registered clients |
| 7 | master | `./tool.sh master_task.py send --task-dir examples/task-sample --copies 2`, `./tool.sh master_task.py list` | both copies done by two different keys; with the default config they wait: `state=judging ... verdict=needs_rerun` |
| 8 | master | `./tool.sh master_judge.py list`, `./tool.sh master_judge.py accept t-...` (or `reject`) for each | final verdict `accepted` / `rejected`, receipt at the client. (Lab line instead: `QNX_SAMPLE_PASS=0`, restart the service: a quorum is accepted at once) |

## Troubleshooting (symptom -> command -> fix)

| Symptom | Look with | Fix |
|---|---|---|
| `FAIL: no config file` or `config value X is empty` | `cat config.env` | `cp config.env.example config.env`, fill the named value |
| `the key file must be mode 600` / `key_file_mode` | `stat -c %a "$QNX_KEY_FILE"` | `chmod 600` the key file |
| `Authorization Violation` at `setup.sh` or `check.sh` (`the broker answered and refuses this key`) | `./check.sh` | the key's public key is not in the master's applied list: the master side runs `master_keylist.py add` + `send` |
| `REFUSED: cannot connect: TimeoutError`, `ConnectionRefusedError` or `Connect call failed` at `setup.sh` | broker: `./run.sh status`; `grep QNX_NS_PID_FILE config.env` | the broker was not reached at all (this is NOT about the key list). Lab: set `QNX_NS_PID_FILE` to the lab broker's `nats.pid` (`<broker QNX_HOME>/broker/nats.pid`); `setup.sh` says so for a lab key file. Else: start the broker, check the address in the key file |
| `ModuleNotFoundError: No module named 'nats'` (or `nkeys`, `nacl`) | - | `./install.sh` was not run, or a tool was started as `python3 tools/X.py`: use `./setup.sh`, `./run.sh`, `./check.sh`, or `export QNX_PYLIB=<the value in config.env>` first |
| a second client is needed (double check) | - | a second config file with its own `QNX_KEY_FILE` and `QNX_STATE_DIR`: `QNX_CONFIG=/path/client-b.env ./run.sh start` (quick start, "A second client") |
| a task has a file `receipts/<task>.later.jsonl`, or `client.log` says `receipt for t-... kept as it is` | `cat $QNX_STATE_DIR/receipts/<task>.json` | a later note of the master named another verdict or only said the task is closed (`not_open`): the FIRST receipt with a real verdict is the proof and stays; the later note is kept beside it, signed. Nothing to do |
| a receipt did not come | `ls $QNX_STATE_DIR/receipts/` | the result still waits for a second key or for the master's own re-run; a receipt sent while this client was away comes at its next announce |
| `certificate verify failed` | - | the key file's authority is not this broker's (for example after a fresh set-up of a lab broker, which makes a new lab authority): ask the user for the right key file, then `./run.sh stop` (a client that still runs keeps the OLD key file: `./run.sh start` on it says `FAIL: the client runs already but is NOT registered`), put the new file's path into `QNX_KEY_FILE`, `./setup.sh`, `./run.sh start`, `./check.sh`; never switch the check off |
| `bad_key_file` | - | the file is damaged or not a `qnx-client-key/1` file: ask the user for a new one |
| `release_mismatch` | `python3 tools/client.py release-hash` | install the release the user named, or the user makes a key file with this hash (lab only: `QNX_NO_RELEASE_CHECK=1`) |
| `bad_capabilities` | `grep QNX_CAPS config.env` | only tags from `k1, ui, api, lang.ar, lang.en`, comma separated |
| connected but not registered, `announce refused: terms_mismatch` | `./check.sh` | set `QNX_TERMS_FILE` to the terms text of the master, `./run.sh stop`, `./run.sh start` |
| connected but not registered, no answer | broker: `./run.sh status` | the dispatcher is away; the client registers by itself at its next announce |
| connection lost (the broker was stopped and started, or the line broke): `./check.sh` says `FAIL: connected to the broker` for a while | `./check.sh` again after some seconds | nothing to do: the client reconnects by itself (every second) and is registered again by its next announce, in the lab too (the lab broker keeps its one network namespace over stop and start). If it stays, the hint after `->` tells the two cases apart: `a new connection with this key file gets through, the running client does not` = the running client is stale (other key file or authority than at its start, or a lab namespace that is gone): `./run.sh stop`, `./run.sh start`; `a new connection fails too (...)` = the broker is away or refuses the key: the rows for that error |
| `./run.sh start`: `FAIL: the client runs already but is NOT registered with the broker` | `./check.sh` | a client that runs keeps the key file, the authority and the capabilities it was started with; a changed config (a new key file after a fresh broker set-up) counts only after `./run.sh stop`, `./run.sh start`. If the broker is only away for the moment, wait: it registers by itself (the start prints a `NOTE` that says so: during the broker's hard stop leave the client running; a stop and start here would end with `FAIL: the lab broker is not running` / `cannot connect` until the broker is back) |
| `FAIL: the client runs in the network namespace of a lab broker that is gone` (`./run.sh start`), or `./check.sh`: `FAIL: the running client sits in the lab broker's present network namespace` | broker: `./run.sh status` | lab only: the lab broker's namespace was made anew after this client started (the broker's `./run.sh lab-down`, or a host reboot); the client is cut off for good: `./run.sh stop`, `./run.sh start`. A plain broker stop and start does NOT cause this |
| after a host reboot, a crash or a `kill -9`: `client.pid` is left behind | `./run.sh status` | nothing to clean by hand: "runs" means the pid file names THIS install's own client (same number, same start time, an argument that names `QNX_STATE_DIR`). A file left behind counts as stopped, also when its number belongs to another process by now; `./run.sh stop` signals nothing foreign and removes it. `./run.sh start` (after the broker runs), `./check.sh`; results that were not acknowledged are sent again. The lock `client.lock` needs nothing either: it ended with its process (never remove the file) |
| two `./run.sh start` at the same moment (two terminals, a script and a person, an agent that runs commands side by side): `NOTE: another start of this install came first: this command started nothing`; in `client.out`: `REFUSED: a client of this install runs already (pid N, it holds the lock .../client.lock); nothing was started`; or `./run.sh start`: `FAIL: a client of this install runs already WITHOUT a pid file`; `./run.sh status`: `running WITHOUT a pid file, pid N` | `./run.sh status`; `tail -2 $QNX_STATE_DIR/client.out` | nothing ran twice. One install (one `QNX_STATE_DIR`) has ONE client: the client itself takes an exclusive lock (`client.lock` beside `client.pid`) before it reads its queue or asks the broker and holds it until it ends. A second one ends at once with the `REFUSED` line (exit code 5) and changes nothing; the start that lost says the `NOTE` and gives its PASS or FAIL about the client that runs. `status` says `stopped` only when no pid file names a client AND nobody holds the lock; `./run.sh stop` ends the lock holder too, so after a stop no client of this install is left that could announce again or take a task with the old key file or runner. `WITHOUT a pid file`: a client holds the lock but `client.pid` does not name it (it is still connecting, or the pid file was removed by hand): ask `./run.sh status` again, or `./run.sh stop`, then `./run.sh start`. The lock ends with its process, also after `kill -9` and a host reboot: there is never a lock file to clean, a lock file that is there and not held means nothing, and no script removes one. Do NOT remove `client.lock` by hand while a client runs. A SECOND client on the same machine is a second install: its own config file (`QNX_CONFIG=FILE`) with its own `QNX_STATE_DIR` and its own key file; two installs run side by side |
| the client gets no task | `./run.sh queue`, `./check.sh` | tasks need tags the client did not announce, or none was sent; a client can never pick a task |
| result `error / runner_failed` | run it by hand: `<runner> $QNX_STATE_DIR/tasks/<task_id>` | the runner must exit 0 and write `result.json` (section 6) |
| result `error / result_not_coded` | `cat $QNX_STATE_DIR/tasks/<task_id>/result.json` | every string must be a short code, no sentences |
| result `blocked / no_session` | - | the master's session note did not come in time (a `k1` task): master side; or raise `QNX_SESSION_WAIT` |
| `results not yet acknowledged` stays | `./run.sh queue`, `./check.sh` | broker or dispatcher away; the client sends them again by itself once it is connected and registered again (`./check.sh` shows both; if `connected` stays FAIL, the row "connection lost") |
| the client ended with exit code 4 | `tail -2 $QNX_STATE_DIR/client.out` | its key was taken off the list; only the master side can list it again |
| `FAIL: the lab broker is not running (QNX_NS_PID_FILE=...)` | broker: `./run.sh status` | lab only: start the broker; `QNX_NS_PID_FILE` must name its `nats.pid`. For a broker on a real address the value is empty |


## 3. Files

| Path | What |
|---|---|
| `tools/client.py` | the client: `run`, `check`, `queue`, `release-hash` |
| `tools/sample_runner.py` | a lab runner that shows the runner contract |
| `tools/qnx_common.py` | shared library (same file in the three skills): NKeys, signed envelope, replay guard, coded-field checks, subjects, TLS-pinned connect |
| `references/protocol.md` | subjects, message shapes, the key file, the state directory, the runner and bridge contracts, refusal codes |
| `sheets/` | test sheets (markdown), `run_sheets.py`, `INDEX.md`, `RESULTS.md` |

Requirements: Python 3.9+, `nats-py`, `nkeys`, `PyNaCl` (`requirements.txt`; tools add `$QNX_PYLIB` to the
import path).

## 4. `client.py`: commands, arguments, examples

```
python3 tools/client.py check --key-file KEYFILE [--no-release-check]
python3 tools/client.py run   --key-file KEYFILE --state-dir DIR --caps k1,api,lang.en --runner "CMD" \
        [--announce-interval 60] [--session-wait 300] [--task-timeout 3600] [--terms-file FILE] [--no-release-check]
python3 tools/client.py queue --state-dir DIR
python3 tools/client.py release-hash
```

| Argument | Meaning |
|---|---|
| `--key-file` | the key file from the user. Must be mode 600, format `qnx-client-key/1`; the seed must match the public key in it |
| `--state-dir` | the client's own directory (mode 700): `state.json` (queue, done, outbox, replay guard), `status.json`, `seq.json`, `spool/`, `tasks/<task_id>/`, `receipts/`, `client.log`, `client.pid` (`NUMBER start=TICKS`), `client.lock` (the lock the running client holds: one state directory, one client; never removed, means nothing when nobody holds it) |
| `--caps` | capability tags, comma separated, from the fixed vocabulary: `k1` (can run a test sheet against a session through the bridge), `ui` (drives a real browser), `api` (script-level steps), `lang.ar`, `lang.en`. A tag outside the vocabulary is refused at start |
| `--runner` | the client's own program that works on one task: called as `CMD <task_dir>` (section 6) |
| `--announce-interval` | seconds between announces while connected (plan default 60; the lab uses 1) |
| `--session-wait` | seconds to wait for the master's session note of a `k1` task before the result `blocked / no_session` |
| `--task-timeout` | seconds a runner may take before the result `error / runner_timeout` |
| `--terms-file` | the terms text; its sha256 is announced. Announcing it is the acceptance of the terms; a hash that differs from the master's list is refused by the broker (`terms_mismatch`) |
| `--no-release-check` | lab only: skip the comparison of this program's release hash with the key file |

- `check` only proves the connection: key file read, authority pinned, key accepted. It prints
  `connected and accepted: cid ...` (exit 0) or `REFUSED: cannot connect: ...` (exit 4). `... Authorization
  Violation` = the broker answered and refuses the key; `TimeoutError` / connection refused = the broker was
  not reached (in the lab: the namespace value `QNX_NS_PID_FILE`).
- These bare `python3 tools/client.py ...` lines need the libraries: `export QNX_PYLIB=<the value in config.env>`
  first (the entry scripts do that themselves), else `ModuleNotFoundError`.
- `run`: one install, one client. Before it reads its queue or connects, `run` takes an exclusive lock on
  `DIR/client.lock` without waiting and holds it until the process ends (the operating system drops it, also after
  `kill -9` or a reboot: nothing to clean). A second `run` on the same `--state-dir` ends at once: `REFUSED: a client
  of this install runs already (pid N, it holds the lock DIR/client.lock); nothing was started`, exit code 5; it
  reads and writes nothing, the first one goes on (two would both announce, both take tasks and write one queue).
  The same refusal comes when `client.pid` names a running client that holds no lock (one of an older version of
  the skill). `check`, `queue` and `release-hash` take no lock. Two state directories = two clients side by side.
- `run` works until SIGTERM or SIGINT. On a clean stop it tells the broker that it leaves. Exit code 4 when
  the broker refuses the key (not in the list, or taken off the list while running).
- `queue` prints what is in progress, what is queued, how many tasks are done and which results are not yet
  acknowledged by the broker.
- `release-hash` prints the sha256 of this client program's release (all `tools/*.py`). The user puts it into
  the key files he makes (`--client-release-sha256`); a client whose program differs refuses to start
  (`release_mismatch`).

Example (lab):

```
python3 tools/client.py check --key-file /home/qnx/lab-keys/x/clients/a.json --no-release-check
python3 tools/client.py run --key-file /home/qnx/lab-keys/x/clients/a.json --state-dir /home/qnx/lab/run/x/clients/a \
        --caps k1,api --runner "python3 tools/sample_runner.py" --announce-interval 60
```

## 5. 18.10 "Client" row, item by item

| 18.10 item | Where in `client.py` | Behaviour |
|---|---|---|
| connecting with the key file from the user | `load_key_file`, `Client.run`, `check` | mode-600 file only; seed and public key must match; the key is proven by signing the server's challenge, the seed never leaves the process and is never printed or logged; `tls://` only |
| pinning the certificate authority and the master's public key | `qnx_common.tls_context`, `take_task`, `take_notice` | the TLS context trusts ONLY the authority in the key file (a broker with any other certificate is not talked to); a task or a note is acted on only when the signature of the pinned master key is valid |
| announcing with coded capabilities, and repeating the announce while connected | `announce`, `announce_loop` | `Announce {capabilities[], client_version, holding[], terms_sha256}` in a signed envelope; repeated every 60 s; EVERY announce is a new envelope (new nonce, sequence number, time): a reused one would be refused by the broker as a replay |
| answering the busy question | `on_down` (`busy`) | signed answer `{re: <question id>, busy, queued}`: `busy` is true while a task is in progress, `queued` is the length of the own queue |
| taking a task, checking its signature, its own queue | `take_task`, `worker` | checks the master's signature and the expiry, the manifest, the sha256 and size of every file; a known task id is answered with its state and never runs twice; answers `started` (idle) or `queued` with the place; queue on disk, first in first out, one in progress |
| the bridge to the session instance | `bridge`, `run_task` | for a `k1` task: waits for the master's signed session note, then offers HTTP on 127.0.0.1 (random port, only while the task runs); each request travels as a signed envelope on `qnx.c.<cid>.sess.<task_id>` and the instance's reply comes back on the client's own reply prefix |
| signed results | `run_task`, `flush_outbox` | `Result {task_id, task_hash, outcome, steps[], findings[], result_hash}`, coded fields only, in a signed envelope; kept in the outbox until the broker acknowledges it; every retry is a new envelope. The master's signed receipt is stored in `receipts/<task_id>.json`; the first receipt with a real verdict is never replaced by a later `not_open` note or by another verdict (`take_notice`, `judged`) |
| announcing again with `holding` after a reconnect | `reco` callback, `holding` | after every reconnect the client announces at once; `holding` lists the task in progress and the queued ones; after a restart a task that was cut off runs again first |

## 6. The runner contract

The runner is the client's own program. `client.py` calls `CMD <task_dir>` with:

- `<task_dir>/task.json`: the task (`task_id`, `task_hash`, `name`, `description`, `needs`, `files`);
- `<task_dir>/files/`: the task's files, already checked against the signed manifest. They are DATA. The
  client never executes them;
- environment: `QNX_TASK_ID`, `QNX_TASK_DIR`, and for a `k1` task `QNX_BRIDGE_URL` (for example
  `http://127.0.0.1:41234`) and `QNX_SESSION_FILE` (JSON with the session-only users from the master's note).

The runner writes `<task_dir>/result.json`: `{"outcome": "pass"|"fail"|"blocked"|"error", "steps": [{"n": 1,
"r": "ok"}], "findings": [{"code": "wrong_total", "step": 3, "sev": 2}]}`. Every string is a short code
(`[A-Za-z0-9_.:-]`, at most 64 characters). Free text is not sent: the client replaces such a result with
`error / result_not_coded`. A non-zero exit code or a missing file gives `error / runner_failed`.

`tools/sample_runner.py` is a working example (it also calls the bridge when one is offered).

## 7. Refusals and errors

| What happens | What the client does |
|---|---|
| key file mode is not 600 | `REFUSED: key_file_mode`, exit 2, nothing connects |
| key file malformed, seed and public key differ, address not `tls://` | `REFUSED: bad_key_file`, exit 2 |
| program is not the release named in the key file | `REFUSED: release_mismatch`, exit 2 |
| capability tag outside the vocabulary | `REFUSED: bad_capabilities`, exit 2 |
| broker certificate not from the pinned authority, broker unreachable | `REFUSED: cannot connect`, exit 4 |
| key not in the broker's list (or removed while running) | `REFUSED: ... refuses this key`, exit 4; no endless reconnect |
| task without a valid master signature, expired, malformed, file hash wrong | signed answer `refused` with the code (`bad_signature`, `expired`, `bad_task`, `missing_file`, `bad_file_hash`); the task never runs |
| note without a valid master signature, for another cid, or replayed | answered `{"ok": false, "code": ...}` (`bad_signature`, `not_for_me`, `replay_nonce`); nothing is stored |
| no session note within `--session-wait` | result `blocked` with finding `no_session` |
| result not acknowledged (broker or dispatcher away) | stays in the outbox, sent again as a new envelope after the next announce |
| the master's answer to a second try of a result | the master counts the FIRST result; it sends its stored receipt again (same verdict) and no `rejected` one. The client renews `receipts/<task>.json` when the verdict is the same |
| a later receipt with ANOTHER verdict, or one that only says `not_open` / `not_assigned` / `task_hash_mismatch`, for a task that has a receipt with a real verdict | the stored receipt stays (it is the contributor's proof, 11.8); the later note is appended, signed, to `receipts/<task>.later.jsonl`; `client.log` names both. The note is still answered `{ok: true}` |
| connection lost | reconnects by itself and announces again with `holding` |

`client.log` holds coded lines only (no payloads, no key material); `status.json` shows `connected`,
`registered`, `announces`, the queue and the outbox.

## 8. Security notes

- **The key file holds the secret seed.** Keep it mode 600; the client refuses any wider mode. Never print,
  copy, commit or send it. The client reads it once, signs with it in memory and writes it nowhere.
- **Honest limit:** the user who made the key file also knows the seed (plan R5-4).
- **Pinning.** The client talks only to a server whose certificate comes from the authority in the key file,
  and obeys only tasks and notes signed by the master key in the key file. A broker that was cloned or taken
  over can therefore delay or drop work but cannot make the client run a forged task.
- **Replay.** A master note is taken once (nonce guard, saved in `state.json`); a task id is taken once.
  Every message the client sends is a new signed envelope.
- **Life of a message.** Short messages (announce, busy answer, task answer, session request) live 300 s. A
  result and the `started` status live as long as their task and at least 7 days, because the broker keeps
  them for a master that is away; the master takes each once (its replay guard keeps the nonce that long, and
  a task takes one result only).
- **TLS first.** The client does the TLS handshake before anything else (`tls_handshake_first`) and reads the
  server's greeting only inside TLS; a server that greets in plain text is not talked to.
- **The bridge** listens on 127.0.0.1 only, on a random port, only while a `k1` task runs. It forwards only
  the method, the path, a few headers and the body; requests are signed; the instance answers only into the
  client's own reply prefix.
- **Only coded fields leave the client.** Free text from a runner is not sent.
- **No other client is visible.** The broker's permissions give a client its own subjects only.

## 9. What this skill does NOT do

- It does not make, change or distribute keys and does not decide whether its key is listed.
- It does not pick tasks, see other clients or talk to the master directly (everything goes through the broker).
- It does not execute task files, and it does not send patches, scripts or prose.
- It does not submit anything to the QualityCheck platform.
- It does not listen on any network address except the loopback bridge.
- It has no flood or rate handling (out of scope by the user's ruling).

## 10. Lab and sheets

```
cd nats-role-client
../nats-role-broker/lab/run_in_ns.sh python3 sheets/run_sheets.py          # all sheets
../nats-role-broker/lab/run_in_ns.sh python3 sheets/run_sheets.py C5       # one tool feature
../nats-role-broker/lab/run_in_ns.sh python3 sheets/run_sheets.py C5-03    # one sheet
```

The sheets use the lab harness of the broker skill and the master skill's tools (`QNX_SKILLS` names the
directory that holds the three skills side by side). At least 5 sheets per tool feature (C1 to C9: 80 sheets);
`sheets/INDEX.md` lists them, `sheets/RESULTS.md` holds the last lab run.
