# QNX three-role NATS protocol (master, broker, clients)

This file is the same in the three role skills. Plan: `qnlean-contributors-nats-plan.md` section 18.

## 1. Relation to the existing NATS skills (same NATS, amended)

- `nats-instant-module` gives the model this work keeps: a user list in the server configuration, applied
  by a reload; default deny; per-identity subjects; a JSON envelope `{request_id, data}` /
  `{request_id, error{code, message}}` with schema checks at the boundary. Amended here: the users are NKey
  PUBLIC keys instead of user names with passwords; the list is written by the dispatcher from the master's
  signed key list instead of by `mint_module_credentials.sh`; there is no admin sniffer and no `>` user; TLS
  is done by the server itself, handshake first (`handshake_first: true` at the server, `tls_handshake_first`
  in every role's connection: nothing is sent or read in plain text); the server image is pinned; no
  JetStream, no WebSocket.
- `nats-http-proxy` gives the idea of the bridge: HTTP carried as request and reply over NATS. Amended
  here: every request is a signed envelope on the client's own session subject, the answer comes back only
  into the client's own reply prefix, and the bridge listens on loopback only while a task runs. The
  `{request_id, data}` shape is kept inside the envelope.
- The module mode of the Smart Pole use is NOT touched: no file of those skills is changed. The role skills
  are new files beside them, and the lab broker is never the Smart Pole broker.

## 2. Keys and identities

- Keys are NATS NKeys of the user type. Public key: 56 characters, starts with `U`. Seed: starts with `SU`.
- `cid` = first 12 characters of the base32 sha256 of the public key. It comes from the key, never from a
  payload.
- Master key: made by `master_key.py init`; its public key is fixed in the broker (`broker.json`).
- Broker's own keys: dispatcher and system-event reader, made by `broker_setup.py`.
- Client keys: made and sent by the user (`user_keytool.py new`); lab keys with `--lab`.
- Session instance keys: made by `master_service.py` per session, role `instance`, `serves: <cid>`.

## 3. Subjects and permissions (plan 18.7; default deny)

| Who | May publish | May subscribe |
|---|---|---|
| Master | `qnx.m.>` | `qnx.b.>`, `_INBOX.m.>` |
| Dispatcher | `qnx.b.>`, `qnx.c.*.down.>`, `_INBOX.>` (replies) | `qnx.m.>`, `qnx.c.*.up.>`, `_INBOX.d.>` |
| Client `<cid>` | `qnx.c.<cid>.up.>`, `qnx.c.<cid>.sess.>`, the reply to a request it received (`allow_responses`, 1 reply, 15 s) | `qnx.c.<cid>.down.>`, `_INBOX.<cid>.>` |
| Session instance serving `<cid>` | `_INBOX.<cid>.>` | `qnx.c.<cid>.sess.>` |
| System-event reader (account `SYS`) | `$SYS.REQ.SERVER.PING`, `$SYS.REQ.SERVER.*.KICK` | `$SYS.ACCOUNT.QNX.CONNECT`, `$SYS.ACCOUNT.QNX.DISCONNECT`, `$SYS.SERVER.*.CLIENT.AUTH.ERR`, `_INBOX.s.>` |

| Subject | From -> to | Payload |
|---|---|---|
| `qnx.m.keys.set` | master -> dispatcher (request) | envelope kind `keys`, data `KeyList` |
| `qnx.m.task.file` | master -> dispatcher (request) | envelope kind `file`, data `Chunk` |
| `qnx.m.task.put` | master -> dispatcher (request) | envelope kind `task`, data `Task` |
| `qnx.m.task.withdraw` | master -> dispatcher (request) | envelope kind `withdraw`, data `{task_id}` |
| `qnx.m.pause` | master -> dispatcher (request) | envelope kind `pause`, data `{paused: bool}` |
| `qnx.m.notice` | master -> dispatcher (request) | envelope kind `notice`, data `{to: cid, type: session|receipt|withdraw, task_id, ...}`; forwarded unchanged |
| `qnx.m.ack` | master -> dispatcher | envelope kind `ack`, data `{upto: n, epoch: e, resend: bool}`: `n` events of broker set-up `e` are taken. Answer (when asked as a request): `{ok, open, epoch, low, next}` |
| `qnx.b.evt.<type>` | dispatcher -> master | event record (section 6) |
| `qnx.c.<cid>.up.announce` | client -> dispatcher (request) | envelope kind `announce`, data `Announce` |
| `qnx.c.<cid>.up.leave` | client -> dispatcher (request) | envelope kind `leave`, data `{}` |
| `qnx.c.<cid>.up.status` | client -> dispatcher (request) | envelope kind `status`, data `{task_id, state}` |
| `qnx.c.<cid>.up.result` | client -> dispatcher (request) | envelope kind `result`, data `Result`; passed to the master unchanged |
| `qnx.c.<cid>.down.busy` | dispatcher -> client (request) | `{q: <question id>}`; answer: envelope kind `busy`, data `{re, busy, queued}` |
| `qnx.c.<cid>.down.file` | dispatcher -> client (request) | `Chunk`; answer `{ok}` |
| `qnx.c.<cid>.down.task` | dispatcher -> client (request) | `{task: <the master's envelope, unchanged>}`; answer: envelope kind `task_answer`, data `{re, task_id, state: started|queued|done|refused, place, reason}` |
| `qnx.c.<cid>.down.notice` | dispatcher -> client (request) | the master's envelope, unchanged; answer `{ok}` |
| `qnx.c.<cid>.sess.<task_id>` | client -> its session instance (request) | envelope kind `sess`, data `{request_id, data: {method, path, headers, body_b64}}`; answer `{request_id, data: {status, headers, body_b64}}` or `{request_id, error: {code, message}}` |

## 4. The signed envelope (plan 11.4)

```
{schema: "qnx/1", kind, cid, task_id, seq, nonce, issued_at, expires_at, payload_sha256, data, sig}
```

`sig` = signature of the sender's key over the canonical JSON (sorted keys, no spaces) of all other fields,
base64url. `cid` is the sender's cid; the master writes `master`. `kind` binds the envelope to one message
type (an addition to the field list of 11.4, so that a signed answer cannot be replayed as another message).
A receiver refuses, in this order: wrong shape (`bad_schema`), `bad_signature`, `bad_kind`, `bad_cid`,
`bad_payload_hash`, an issue time more than 5 minutes in the future (`clock_skew`), `expired`, a nonce seen
before (`replay_nonce`), a sequence number that does not grow (`replay_seq`, per sender and kind).
Short messages live 5 minutes; a task lives until its `expires_at`. A client's `result` and `status` live as
long as their task and at least 7 days (`result_expiry`): the broker keeps them in an event until the master
acknowledges it, and a master that was away longer than 5 minutes must still be able to take them; the
receiver's replay guard keeps the nonce until the envelope's `expires_at`, so the long life opens no replay.
EVERY message is a new envelope; the 60 second announce is never a reused one. Lab only: `QNX_SHORT_TTL=N`
shortens (never lengthens) the life of a short message.

Who checks what: the dispatcher checks every master message (master key from `broker.json`) and every client
message (key from the applied list). The client checks tasks and notes against the master key in its key
file (a task is deduplicated by `task_id`, a note by its nonce). The master checks every client envelope the
broker passes on against the key in its OWN list.

## 5. Message data

- `KeyList {version, keys[{public_key, role: client|instance, serves}], terms_sha256}`: always the whole
  list; `version` must grow; an empty list is valid; the master's and the broker's own keys are never in it.
- `Task {task_id, task_hash, name, description, needs[], files[{name, sha256, bytes}], expires_at}`.
  `task_hash` = sha256 over name, description, needs, the files' hashes and the instance image hash.
- `Chunk {task_id, name, i, n, b64}`: 256 KB raw per chunk; the file is checked against the signed manifest.
- `Announce {capabilities[], client_version, holding[], terms_sha256}`: tags only (`^[a-z0-9][a-z0-9.]{0,31}$`).
- `Result {task_id, task_hash, outcome: pass|fail|blocked|error, steps[{n, r}], findings[{code, step, sev}],
  result_hash}`: every string is a code (`^[A-Za-z0-9_.:-]{1,64}$`); `result_hash` = sha256 over outcome,
  steps and findings.
- Capability vocabulary (fixed by the master skill): `k1`, `ui`, `api`, `lang.ar`, `lang.en`.

## 6. Events for the master

`{n, epoch, type, ts, body}` on `qnx.b.evt.<type>`; `n` is a running number, `epoch` names one broker
set-up. Kept by the dispatcher until acknowledged (`qnx.m.ack`). An acknowledgement drops events only when its
`epoch` is the dispatcher's own (another epoch, or none, counts as `upto` 0), so the numbers of an earlier set-up
never acknowledge the events of a fresh one. `resend: true` sends the open events again in order (at most once a
second for the same `upto`). The master asks with a request at its start, after a reconnect and when a number is
missing (once per awaited number, again after 5 s): from the answer it learns the epoch (a new one is recorded as
`broker.epoch` and the count restarts at 0) and the lowest open number `low` (`next` when nothing is open); numbers it
waits for below that do not exist any more and are recorded as `events.lost {epoch, from, to}` and skipped. Types: `keys.applied`, `register.announce`,
`register.remove` (`why`: `left`, `gone`, `key_removed`, `unanswered_task`; `held`: task ids),
`register.reset`, `task.held` (`reason`: `no_capable_client`, `no_answer`, `paused`), `task.assigned` (`cid`, `state`,
`place`), `task.refused`, `task.expired`, `task.withdrawn`, `client.unanswered`, `client.duplicate`,
`client.refused_message`, `status` (client envelope), `result` (client envelope, unchanged), `refused`
(a refused connection), `paused`.

## 7. State on disk

- Broker directory: `broker.json` (fixed part), `nats-server.conf`, `accounts.conf` (written by the
  dispatcher), `state.json` (applied list, tasks, order, open events, pause flag, round robin pointer, replay
  guard, epoch), `register.json` (snapshot for reading), `refused.jsonl`, `spool/<task_id>/`, logs, pid files.
- Master directory: `master.json`, `keylist.json`, `bans.json`, `seq.json`, `audit.jsonl` (+ `.head`),
  `tasks/<task_id>/{task.json, files/, assign.json, result.json, verdict.json}`, `receipts/`, `sessions/`,
  `service-state.json` (events taken, replay guard, open sessions, held statuses), `announced.json`,
  `judge-queue.jsonl`, `paused.json`. `keylist.json` holds `keys` (the local list), `sent_keys` (the client keys
  the operator last applied: the only base the session code and `stop-key` send) and `all_out` (stop-all in
  force). `task.json` and `verdict.json` are changed under a lock file (`*.lock`); `receipts/<task>-<cid>.json`
  holds the receipt envelope and `delivered`.
- Client directory: `state.json` (queue, running, done, outbox, replay guard, sessions), `status.json`,
  `seq.json`, `spool/`, `tasks/<task_id>/{task.json, files/, result.json, session.json}`, `receipts/`.
- One install, one process: `dispatcher.lock` and `lab-ns.lock` (broker directory), `service.lock` (master
  directory) and `client.lock` (client directory) are held (an exclusive `flock` that is not waited for) by the
  dispatcher, the lab namespace holder, the master service and the client for their whole life. A second one
  ends at once with `REFUSED: a ... of this install runs already`, exit code 5, and changes nothing. The file
  holds `NUMBER start=TICKS id=START_ID` of its holder. `start.lock` (broker directory) is held only while
  `broker_ctl.py start` works (a second start waits for it). A lock ends with its process; the files are never
  removed and mean nothing when nobody holds them.
- Client key file `qnx-client-key/1` (mode 600): `seed, public_key, cid, broker_url, ca_pem,
  master_public_key, client_release_sha256, lab`.

## 8. Verdicts of the master (plan 11.5)

`accepted` (`gold_match`, `quorum_agreed`, `our_rerun_*`), `rejected` (`gold_mismatch`, `not_assigned`,
`not_open`, `task_hash_mismatch`, `our_rerun_*`), `pending_quorum` (`waiting_second_key`), `needs_rerun`
(`quorum_disagree`, `fail_claim`, `sampled`). A result that fails the signature, the list or the coded-field
check is refused and only recorded in the audit copy (`result.refused`).

`needs_rerun` ends by our own re-run only: the judge command of the master service, or `master_judge.py accept |
reject | run` (`by: command | hand` in `verdict.json` and in the audit record). A final verdict is written once
(`already_judged`). A result is paired for a quorum only with a result that is still `pending_quorum`.
Other audit records of the master service: `status.rejected` (`not_assigned`: a `started` from a client the task
was not given to), `session.refused` (the client's key is not in the applied list, or stop-all), `session.start`,
`session.end`, `keylist.not_sent` (a session or `stop-key` list was not sent because stop-all is in force).
A receipt that was not delivered is sent again as a new note when its client announces.
