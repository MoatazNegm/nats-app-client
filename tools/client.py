#!/usr/bin/env python3
"""client: the client (contributor node) role of the QNX NATS architecture (plan 18.3-18.7).

run           connect with the key file from the user, announce, answer the busy question, take tasks,
              keep the own queue on disk, run one task at a time, send signed results
check         only prove the connection: key file, pinned authority, key accepted by the broker
queue         show the own queue and what is in progress
release-hash  print the sha256 of this client program's release (the user puts it into key files)
The client only dials out. It pins the certificate authority and the master's public key from the
key file, acts on a task or a note only with a valid master signature, and never prints the seed."""
import argparse, asyncio, glob, hashlib, json, os, shlex, shutil, signal, sys, time, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qnx_common import (Key, Refused, ReplayGuard, S, SeqStore, VOCAB, append_line, canon, check_chunk, check_files,
                        check_tags, check_task, connect, die, loads, make_result, now, open_env, read_json,
                        read_secret_file, request_json, result_expiry, seal, sha256hex, store_chunk, valid_pub, write_json,
                        b64e, b64d, single_instance, write_pid, HEX64_RE)

CLIENT_VERSION = "qnxc-1.0"
HERE = os.path.dirname(os.path.abspath(__file__))

def release_hash():
    h = hashlib.sha256()
    for p in sorted(glob.glob(os.path.join(HERE, "*.py"))):
        h.update(os.path.basename(p).encode() + b"\0" + open(p, "rb").read() + b"\0")
    return h.hexdigest()

def load_key_file(path, release_check=True):
    """The key file from the user: seed, broker address, authority to pin, master public key."""
    kf = loads(read_secret_file(path))                       # refuses any mode but 600
    need = {"format", "seed", "public_key", "cid", "broker_url", "ca_pem", "master_public_key",
            "client_release_sha256", "lab"}
    if not isinstance(kf, dict) or set(kf) != need or kf["format"] != "qnx-client-key/1":
        raise Refused("bad_key_file", "not a qnx-client-key/1 file")
    key = Key(kf["seed"])
    if key.pub != kf["public_key"] or key.cid != kf["cid"]:
        raise Refused("bad_key_file", "the seed does not match the public key in the file")
    if not valid_pub(kf["master_public_key"]):
        raise Refused("bad_key_file", "master public key")
    if not kf["broker_url"].startswith("tls://") or "BEGIN CERTIFICATE" not in kf["ca_pem"]:
        raise Refused("bad_key_file", "broker address must be tls:// and an authority must be given")
    if release_check and kf["client_release_sha256"] and kf["client_release_sha256"] != release_hash():
        raise Refused("release_mismatch", "this client program is not the release named in the key file")
    return kf, key


NOT_JUDGED = ("not_open", "not_assigned", "task_hash_mismatch")   # a refusal of the master, not a verdict on a result

def judged(d):
    """True for the data of a receipt that carries a real verdict on a result."""
    return d.get("verdict") in ("accepted", "rejected") and d.get("why") not in NOT_JUDGED


class Client:
    def __init__(self, a):
        self.a = a
        self.kf, self.key = load_key_file(a.key_file, not a.no_release_check)
        self.cid, self.master = self.key.cid, self.kf["master_public_key"]
        self.dir = os.path.abspath(a.state_dir)
        os.makedirs(self.dir, mode=0o700, exist_ok=True)
        # One install (one state directory), one client: the lock is taken BEFORE the queue is read and the broker
        # is asked, and kept until this process ends. A second client on the same --state-dir ends here: REFUSED,
        # exit code 5 (two would both announce, both take tasks and write the same queue).
        single_instance(self.p("client.pid"), "client", stale=[self.p("status.json")])
        self.caps = check_tags([c for c in a.caps.split(",") if c], vocab=VOCAB)
        self.terms = ""
        if a.terms_file:
            with open(a.terms_file, "rb") as f:
                self.terms = sha256hex(f.read())             # announcing this hash is the acceptance (18.3)
        self.st = read_json(self.p("state.json")) or {"queue": [], "running": None, "tasks": {}, "done": {},
                                                      "outbox": {}, "seen": {}, "sessions": {}}
        if self.st["running"]:                                # a task cut off by a restart runs again first
            self.st["queue"].insert(0, self.st["running"])
            self.st["running"] = None
        self.guard = ReplayGuard(self.st["seen"])
        self.seq = SeqStore(self.p("seq.json"))
        self.left, self.auth_errors, self.proc, self.cancelled = False, 0, None, set()
        self.info = {"cid": self.cid, "connected": False, "registered": False, "announces": 0, "refused": ""}
        # The status file says "not connected, not registered" from the first moment of this run, before the broker
        # is asked: a reader never sees what an earlier run (ended by kill -9) left behind as if it were now.
        self.save()

    def p(self, *n):
        return os.path.join(self.dir, *n)

    def log(self, *a):
        with open(self.p("client.log"), "a") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), " ".join(str(x) for x in a)))

    def save(self):
        write_json(self.p("state.json"), self.st)
        write_json(self.p("status.json"), dict(self.info, running=self.st["running"], queue=self.st["queue"],
                                               done=sorted(self.st["done"]), outbox=sorted(self.st["outbox"]),
                                               pid=os.getpid(), written=int(time.time())))

    def sealed(self, kind, data, task_id="", expires_at=None):
        return canon(seal(self.key, kind, data, self.seq, task_id=task_id, expires_at=expires_at))

    def holding(self):
        return ([self.st["running"]] if self.st["running"] else []) + list(self.st["queue"])

    # ---------- connection and announce ----------
    async def run(self):
        self.wake, self.stop, self.session_ev = asyncio.Event(), asyncio.Event(), asyncio.Event()   # in the running loop
        async def err(e):
            if "authorization violation" in str(e).lower():
                self.auth_errors += 1
                if self.auth_errors >= 3:
                    self.info["refused"] = "key_refused"
                    self.stop.set()
        async def disc():
            self.info.update(connected=False, registered=False); self.save()
            self.log("disconnected from the broker (it is tried again by itself)")
        async def reco():
            self.auth_errors = 0
            self.info["connected"] = True
            self.log("connected again: announcing again, holding", len(self.holding()))
            asyncio.ensure_future(self.announce())            # after a reconnect: announce again, with holding
        try:
            probe = await connect(self.kf["broker_url"], self.key, S.inbox(self.cid), ca_pem=self.kf["ca_pem"],
                                  name="qnx-client-probe", allow_reconnect=False)   # a refusal shows at once
            await probe.close()
            self.nc = await connect(self.kf["broker_url"], self.key, S.inbox(self.cid), ca_pem=self.kf["ca_pem"],
                                    name="qnx-client", error_cb=err, disconnected_cb=disc, reconnected_cb=reco)
        except Exception as e:
            self.info["refused"] = "connect_failed"; self.save()
            die("cannot connect: %s" % (str(e)[:120] or type(e).__name__), 4)
        self.info["connected"] = True
        self.log("client up: connected to", self.kf["broker_url"], "as", self.cid, "capabilities", ",".join(self.caps),
                 "queue", len(self.st["queue"]), "running", self.st["running"] or "-")
        write_pid(self.p("client.pid"))                   # number + start time: the identity test of every reader
        await self.nc.subscribe(S.down(self.cid, "*"), queue="one", cb=self.on_down)
        for s in (signal.SIGTERM, signal.SIGINT):
            asyncio.get_event_loop().add_signal_handler(s, self.stop.set)
        tasks = [asyncio.ensure_future(self.announce_loop()), asyncio.ensure_future(self.worker())]
        self.wake.set()
        await self.stop.wait()
        for t in tasks:
            t.cancel()
        if self.proc and self.proc.returncode is None:
            self.proc.kill()
        self.log("stop: leaving the broker; queue kept on disk:", len(self.st["queue"]), "running:", self.st["running"] or "-")
        if self.nc.is_connected:
            try:
                self.left = True
                await self.nc.request(S.up(self.cid, "leave"), self.sealed("leave", {}), timeout=2)
            except Exception:
                pass
        try:
            await self.nc.close()
        except Exception:
            pass
        self.info.update(connected=False, registered=False); self.save()
        if self.info["refused"]:
            die("the broker refuses this key (not in the key list)", 4)

    async def announce(self):
        """One announce = one NEW signed envelope (new nonce, sequence number, time)."""
        if self.left or not self.nc.is_connected:
            return
        d = {"capabilities": self.caps, "client_version": CLIENT_VERSION, "holding": self.holding(),
             "terms_sha256": self.terms}
        try:
            was = self.info.get("registered")
            res = loads((await self.nc.request(S.up(self.cid, "announce"), self.sealed("announce", d), timeout=5)).data)
            self.info["registered"] = bool(res.get("ok"))
            # logged when the answer changes AND for the first answer of a run (a client that starts unregistered
            # and is refused would otherwise say nothing about why)
            if self.info["registered"] != was or not self.info["announces"] or res.get("code", "") != self.info.get("announce_code", ""):
                self.log("announce answered by the broker: registered" if res.get("ok") else
                         "announce answered by the broker: NOT registered, code %s" % res.get("code", ""))
            self.info["announces"] += 1
            self.info["announce_code"] = res.get("code", "")
        except Exception as e:
            self.info["registered"] = False
            self.log("announce not answered", type(e).__name__)
        self.save()
        await self.flush_outbox()

    async def announce_loop(self):
        while True:                                           # repeat while connected (plan 18.4, Review 8)
            await self.announce()
            await asyncio.sleep(self.a.announce_interval)

    # ---------- what the broker sends down ----------
    async def on_down(self, msg):
        what = msg.subject.rsplit(".", 1)[1]
        try:
            if what == "busy":
                q = loads(msg.data).get("q", "")
                out = self.sealed("busy", {"re": str(q)[:64], "busy": self.st["running"] is not None,
                                           "queued": len(self.st["queue"])})
            elif what == "file":
                c = check_chunk(loads(msg.data))
                if c["task_id"] in self.st["tasks"] or c["task_id"] in self.st["done"]:
                    out = canon({"ok": True, "known": True})
                else:
                    store_chunk(self.p("spool"), c)
                    out = canon({"ok": True})
            elif what == "task":
                out = self.take_task(loads(msg.data))
            elif what == "notice":
                out = canon(self.take_notice(loads(msg.data)))
            else:
                return
        except Refused as r:
            self.log("refused", what, r.code)
            out = canon({"ok": False, "code": r.code})
        except Exception:
            self.log("error", traceback.format_exc()[-400:])
            out = canon({"ok": False, "code": "internal"})
        if msg.reply:
            await msg.respond(out)

    def take_task(self, m):
        env = m.get("task") if isinstance(m, dict) else None
        nonce = env.get("nonce", "") if isinstance(env, dict) else ""
        tid, place, reason = "", 0, ""
        try:
            d = open_env(env, self.master, kind="task", cid="master")     # the master's signature, expiry
            check_task(d)
            tid = d["task_id"]
            if env["task_id"] != tid:
                raise Refused("bad_task")
            if tid in self.st["done"]:
                state = "done"
            elif tid == self.st["running"]:
                state = "started"
            elif tid in self.st["queue"]:
                state, place = "queued", self.st["queue"].index(tid) + 1
            else:
                check_files(self.p("spool"), d)                             # sha256 and size of every file
                os.makedirs(self.p("tasks"), mode=0o700, exist_ok=True)
                shutil.rmtree(self.p("tasks", tid), ignore_errors=True)
                os.makedirs(self.p("tasks", tid), mode=0o700)
                if os.path.isdir(self.p("spool", tid)):
                    shutil.move(self.p("spool", tid), self.p("tasks", tid, "files"))
                else:
                    os.makedirs(self.p("tasks", tid, "files"))
                write_json(self.p("tasks", tid, "task.json"), d)
                self.st["tasks"][tid] = {"env": env}
                idle = self.st["running"] is None and not self.st["queue"]
                self.st["queue"].append(tid)                                # the client's own queue, first in first out
                state, place = ("started", 0) if idle else ("queued", len(self.st["queue"]))
                self.save()
                self.wake.set()
                self.log("task taken", tid, "needs", ",".join(d["needs"]), "->", state, "place", place, "(own queue: %d)" % len(self.st["queue"]))
        except Refused as r:
            state, reason = "refused", r.code
            self.log("task refused", r.code)
        return self.sealed("task_answer", {"re": nonce, "task_id": tid, "state": state, "place": place,
                                           "reason": reason}, task_id=tid if tid else "")

    def take_notice(self, env):
        d = open_env(env, self.master, kind="notice", cid="master", guard=self.guard, signer="master",
                     check_seq=False)                                       # signature, expiry, replay (nonce)
        if not isinstance(d, dict) or d.get("to") != self.cid:
            raise Refused("not_for_me")
        tid, typ = str(d.get("task_id", "")), d.get("type")
        if typ == "session":
            self.st["sessions"][tid] = d
            self.session_ev.set()
        elif typ == "receipt":
            # receipts/<task>.json is the contributor's proof (11.8), kept with the master's signature. The FIRST
            # receipt that carries a real verdict stays: a later note that only says the task is closed
            # (rejected / not_open ...), or that names another verdict, never replaces it; it is kept beside it,
            # signed, in receipts/<task>.later.jsonl. The same verdict sent again just renews the file.
            os.makedirs(self.p("receipts"), mode=0o700, exist_ok=True)
            path = self.p("receipts", tid + ".json")
            old = (read_json(path) or {}).get("data") or {}
            if judged(old) and (not judged(d) or d.get("verdict") != old.get("verdict")):
                append_line(self.p("receipts", tid + ".later.jsonl"), env)
                self.log("receipt for", tid, "kept as it is (%s / %s); a later note (%s / %s) was put aside" % (
                    old.get("verdict"), old.get("why"), d.get("verdict"), d.get("why")))
            else:
                write_json(path, env)
        elif typ == "withdraw":
            if tid in self.st["queue"]:
                self.st["queue"].remove(tid)
                self.st["tasks"].pop(tid, None)
            elif tid == self.st["running"]:
                self.cancelled.add(tid)
                if self.proc and self.proc.returncode is None:
                    self.proc.kill()
        else:
            raise Refused("bad_notice")
        self.save()
        return {"ok": True}

    # ---------- the own queue: one task in progress at a time ----------
    async def worker(self):
        while True:
            await self.wake.wait()
            self.wake.clear()
            while self.st["queue"]:
                tid = self.st["queue"].pop(0)
                self.st["running"] = tid
                self.save()
                try:
                    await self.run_task(tid)
                except Exception:
                    self.log("error", traceback.format_exc()[-600:])
                self.st["running"] = None
                self.st["tasks"].pop(tid, None)
                self.st["sessions"].pop(tid, None)
                self.save()
                await self.flush_outbox()

    async def run_task(self, tid):
        task = self.st["tasks"][tid]["env"]["data"]
        try:
            # a status lives as long as its task (not 5 minutes): the broker keeps it for a master that is away
            await self.nc.request(S.up(self.cid, "status"), self.sealed("status", {"task_id": tid, "state": "started"},
                                  task_id=tid, expires_at=result_expiry(task["expires_at"])), timeout=5)
        except Exception:
            pass
        self.log("task started", tid)
        env = dict(os.environ, QNX_TASK_ID=tid, QNX_TASK_DIR=self.p("tasks", tid))
        server, res = None, None
        if "k1" in task["needs"]:                                           # black-box task: wait for the session note
            t0 = time.time()
            while tid not in self.st["sessions"] and time.time() - t0 < self.a.session_wait and tid not in self.cancelled:
                self.session_ev.clear()
                try:
                    await asyncio.wait_for(self.session_ev.wait(), 0.5)
                except asyncio.TimeoutError:
                    pass
            if tid not in self.st["sessions"]:
                res = ("blocked", [], [{"code": "no_session"}])
            else:
                sf = self.p("tasks", tid, "session.json")
                write_json(sf, self.st["sessions"][tid])
                server = await asyncio.start_server(lambda r, w: self.bridge(tid, r, w), "127.0.0.1", 0)
                env.update(QNX_SESSION_FILE=sf, QNX_BRIDGE_URL="http://127.0.0.1:%d" % server.sockets[0].getsockname()[1])
        if res is None and tid not in self.cancelled:
            rf = self.p("tasks", tid, "result.json")
            try:
                self.proc = await asyncio.create_subprocess_exec(*(shlex.split(self.a.runner) + [self.p("tasks", tid)]), env=env)
                rc = await asyncio.wait_for(self.proc.wait(), self.a.task_timeout)
                r = read_json(rf) if rc == 0 else None
                res = (r["outcome"], r.get("steps", []), r.get("findings", [])) if isinstance(r, dict) and "outcome" in r \
                    else ("error", [], [{"code": "runner_failed"}])
            except asyncio.TimeoutError:
                self.proc.kill()
                res = ("error", [], [{"code": "runner_timeout"}])
            except Exception:
                res = ("error", [], [{"code": "runner_failed"}])
        if server:
            server.close()
        if tid in self.cancelled:                                           # withdrawn by the master: no result
            self.cancelled.discard(tid)
            self.st["done"][tid] = {"at": now(), "outcome": "withdrawn"}
            return
        try:
            result = make_result(tid, task["task_hash"], *res)              # coded fields only, or refused here
        except Refused:
            result = make_result(tid, task["task_hash"], "error", [], [{"code": "result_not_coded"}])
        self.st["outbox"][tid] = result
        self.st["done"][tid] = {"at": now(), "outcome": result["outcome"], "task_expires_at": task["expires_at"]}
        self.save()
        self.log("task done", tid, "outcome", result["outcome"], "(signed result goes to the broker)")

    async def flush_outbox(self):
        for tid, result in list(self.st["outbox"].items()):               # every try is a NEW signed envelope
            try:                                                           # that lives as long as its task (18.6 step 7)
                exp = result_expiry((self.st["done"].get(tid) or {}).get("task_expires_at", 0))
                res = loads((await self.nc.request(S.up(self.cid, "result"), self.sealed("result", result, task_id=tid,
                                                                                         expires_at=exp), timeout=5)).data)
                if res.get("ok"):
                    del self.st["outbox"][tid]
                    self.save()
            except Exception as e:
                self.log("result not acknowledged yet", tid, type(e).__name__)

    # ---------- the bridge to the session instance (request and reply through the broker) ----------
    async def bridge(self, tid, reader, writer):
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
            lines = head.decode("latin1").split("\r\n")
            method, path = lines[0].split(" ")[:2]
            hdr = dict((k.strip().lower(), v.strip()) for k, v in (l.split(":", 1) for l in lines[1:] if ":" in l))
            n = int(hdr.get("content-length", "0"))
            if n > 512 * 1024:
                raise Refused("too_large")
            body = await reader.readexactly(n) if n else b""
            rid = sha256hex(os.urandom(16))[:16]
            req = {"request_id": rid, "data": {"method": method, "path": path,
                   "headers": {k: hdr[k] for k in ("content-type", "authorization", "cookie", "accept") if k in hdr},
                   "body_b64": b64e(body)}}
            m = await self.nc.request(S.sess(self.cid, tid), self.sealed("sess", req, task_id=tid), timeout=30)
            rep = loads(m.data)
            if rep.get("request_id") != rid or "data" not in rep:
                raise Refused("bad_session_reply", str(rep.get("error", ""))[:60])
            d = rep["data"]
            out, status = b64d(d.get("body_b64", "")), int(d.get("status", 502))
            extra = "".join("%s: %s\r\n" % (k, v) for k, v in d.get("headers", {}).items()
                            if k.lower() in ("content-type", "set-cookie", "location"))
        except Exception as e:
            out, status, extra = canon({"error": getattr(e, "code", type(e).__name__)}), 502, "content-type: application/json\r\n"
        writer.write(("HTTP/1.1 %d X\r\ncontent-length: %d\r\nconnection: close\r\n%s\r\n" % (status, len(out), extra)).encode() + out)
        try:
            await writer.drain()
        finally:
            writer.close()


async def check(a):
    kf, key = load_key_file(a.key_file, not a.no_release_check)
    try:
        nc = await connect(kf["broker_url"], key, S.inbox(key.cid), ca_pem=kf["ca_pem"], name="qnx-client-check",
                           allow_reconnect=False)
    except Exception as e:
        die("cannot connect: %s" % (str(e)[:160] or type(e).__name__), 4)
    await nc.close()
    print("connected and accepted: cid %s at %s (authority pinned, master key %s...)" % (key.cid, kf["broker_url"],
                                                                                        kf["master_public_key"][:8]))

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["run", "check", "queue", "release-hash"])
    ap.add_argument("--key-file", help="the key file from the user (mode 600)")
    ap.add_argument("--state-dir", help="the client's own directory (queue, task files, receipts)")
    ap.add_argument("--caps", default="", help="capability tags, comma separated (vocabulary: %s)" % ",".join(VOCAB))
    ap.add_argument("--runner", default="", help="the client's own program that works on a task: CMD <task_dir>")
    ap.add_argument("--announce-interval", type=float, default=60.0, help="seconds between announces (plan default 60)")
    ap.add_argument("--session-wait", type=float, default=300.0, help="seconds to wait for the session note of a k1 task")
    ap.add_argument("--task-timeout", type=float, default=3600.0, help="seconds a runner may take")
    ap.add_argument("--terms-file", help="the terms text; its sha256 is announced (acceptance, 18.3)")
    ap.add_argument("--no-release-check", action="store_true", help="lab only: skip the release sha256 check")
    a = ap.parse_args()
    try:
        if a.cmd == "release-hash":
            print(release_hash())
        elif a.cmd == "queue":
            st = read_json(os.path.join(a.state_dir or die("--state-dir is required"), "state.json")) or {}
            print("in progress: %s\nqueued: %s\ndone: %d\nresults not yet acknowledged: %s" % (
                st.get("running") or "-", ",".join(st.get("queue", [])) or "-", len(st.get("done", {})),
                ",".join(st.get("outbox", {})) or "-"))
        elif a.cmd == "check":
            asyncio.run(check(a if a.key_file else die("--key-file is required")))
        else:
            if not (a.key_file and a.state_dir and a.runner):
                die("run needs --key-file, --state-dir and --runner")
            asyncio.run(Client(a).run())
    except Refused as r:
        die(str(r))

if __name__ == "__main__":
    main()
