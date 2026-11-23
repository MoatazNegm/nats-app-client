# qnx-client: the client app (a contributor's worker)

A client connects to the broker with the key file it got from the user, pins the broker's certificate authority
and the master's public key (both are inside the key file), announces its coded capabilities and repeats the
announce while connected (every announce is a new signed envelope), answers the broker's busy question, takes
tasks (only ones signed by the master), keeps its own first-in-first-out queue on disk, runs one task at a time
and sends signed results. This app is the `nats-role-client` skill (commit in `docs/SKILL-COMMIT`, full text in
`docs/SKILL.md`) made into a long-running service. The client makes NO key.

## Quick start A: container (the lab does exactly this, see `../README.md`)

```
cd /home/qnx/nats-apps && ./lab-up.sh
docker exec nats-client1 ./app.sh status          # ... verdict: UP
docker exec nats-client1 ./app.sh whoami          # public key, cid, broker address (never the seed)
docker exec nats-client1 ./app.sh connect-test    # PASS: connected and accepted: cid ... (authority pinned, ...)
docker exec nats-client1 ./app.sh queue           # in progress / queued / done
```

The container runs `./app.sh run` (foreground): start, start again when the client ended, stop on `docker stop`
(the client then tells the broker that it leaves). A key that is not in the master's list is refused by the broker:
the app is DOWN and tries again (the wait doubles from `QNX_APP_RETRY` up to `QNX_APP_RETRY_MAX`), and gets UP by
itself once the master listed the key. Mounts: `/etc/qnx/config.env` (read-only), `/keys/key.json` (read-only,
mode 600), `/data` (state and logs, `/data/client`). Nothing is baked into the image.

Inside a container `./app.sh restart` restarts the services in place (the supervisor starts them again);
`./app.sh stop` ends the supervisor and with it the container: use `docker stop` and `docker start` for that.

## Quick start B: on a host (no container)

```
cd client
cp config.env.example config.env     # fill QNX_HOME, QNX_KEY_FILE (from the user, mode 600), QNX_CAPS; QNX_NS_PID_FILE= (empty) for a broker on a real address
./app.sh install
./app.sh setup                       # checks the key file and proves the connection
./app.sh start && ./app.sh check     # RESULT: PASS (start) / RESULT: PASS (check)
```

## Commands (`./app.sh ...`)

| Command | Does |
|---|---|
| `install`, `setup` | one-time steps |
| `start`, `stop`, `restart`, `status`, `check`, `run`, `logs [N]`, `selftest`, `version` | the service (as in the broker app) |
| `queue` | the client's own queue |
| `whoami [KEYFILE]` | PUBLIC key, cid, broker address of a key file |
| `connect-test [KEYFILE]` | one connection with the key file: PASS when the broker accepts the key |

## State (all under `QNX_STATE_DIR`, restart-safe)

`state.json` (queue, task at work, done, results not yet acknowledged), `status.json` (connected, registered,
announces), `seq.json` (sequence numbers never go back), `tasks/<id>/` (task.json, files/, result.json),
`receipts/`, `client.log` (connect, announce answer, task taken / started / done, reconnect), `app.log`.
A task cut off by a restart runs again first; a finished task is never run twice.

## Runner

`QNX_RUNNER` = your program, called as `CMD <task_dir>`; it writes `<task_dir>/result.json` with coded fields only.
Empty = the sample runner. LAB ONLY: `tools/lab_runner.py` reads `QNX_STATE_DIR/lab-sleep` (seconds per task) and
`lab-outcome` at each task, so a lab can make a client busy without a restart.

## Tests

Self-test: `./app.sh selftest`. Sheets (features C1-C5): `../sheets/INDEX.md`, results `../sheets/RESULTS.md`.
