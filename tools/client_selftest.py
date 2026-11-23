#!/usr/bin/env python3
"""client_selftest: proves the client program without a broker, in a throwaway directory.
The key file used here is a throwaway made for this test only (a real key file comes from the user).
Prints PASS/FAIL per step and RESULT; exit 0 or 1."""
import argparse, json, os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import qnx_common as q
import client as c

RES = []
def step(ok, text):
    RES.append(bool(ok))
    print("%s: %s" % ("PASS" if ok else "FAIL", text), flush=True)

def refused(fn, code):
    try:
        fn()
    except q.Refused as r:
        return r.code == code
    return False

CA = "-----BEGIN CERTIFICATE-----\nselftest\n-----END CERTIFICATE-----\n"

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", required=True)
    d = os.path.abspath(ap.parse_args().dir)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, mode=0o700)
    try:
        seed, pub = q.new_seed()
        mpub = q.new_seed()[1]
        key = q.Key(seed)
        body = {"format": "qnx-client-key/1", "seed": seed, "public_key": pub, "cid": key.cid, "broker_url": "tls://localhost:4222",
                "ca_pem": CA, "master_public_key": mpub, "client_release_sha256": c.release_hash(), "lab": True}
        kf = os.path.join(d, "key.json")
        def write(b, mode=0o600):
            if os.path.exists(kf):
                os.remove(kf)
            fd = os.open(kf, os.O_WRONLY | os.O_CREAT, mode)
            with os.fdopen(fd, "w") as f:
                json.dump(b, f)
            os.chmod(kf, mode)
        write(body)
        k2 = c.load_key_file(kf)[1]
        step(k2.pub == pub and seed not in repr(k2), "a mode-600 key file loads; the seed is not shown")
        write(body, 0o644)
        step(refused(lambda: c.load_key_file(kf), "key_file_mode"), "a key file with a wider mode is refused")
        write(dict(body, public_key=mpub))
        step(refused(lambda: c.load_key_file(kf), "bad_key_file"), "a key file whose seed and public key differ is refused")
        write(dict(body, client_release_sha256="0" * 64))
        step(refused(lambda: c.load_key_file(kf), "release_mismatch"), "a client program that is not the named release refuses to start")
        write(dict(body, broker_url="nats://localhost:4222"))
        step(refused(lambda: c.load_key_file(kf), "bad_key_file"), "a broker address without TLS is refused")
        step(refused(lambda: q.check_tags(["can do everything"], vocab=q.VOCAB), "bad_capabilities"), "capabilities are coded tags from the vocabulary only")
        mkey = q.Key(q.new_seed()[0])
        task = {"task_id": "t-selftest01", "task_hash": "a" * 64, "name": "s", "description": "s", "needs": ["api"], "files": [],
                "expires_at": q.now() + 60}
        env = q.seal(mkey, "task", task, q.SeqStore(), cid="master", task_id="t-selftest01", expires_at=task["expires_at"])
        ok = q.open_env(env, mkey.pub, kind="task", cid="master") == task
        step(ok and refused(lambda: q.open_env(env, mpub, kind="task", cid="master"), "bad_signature"),
             "a task is accepted only with the pinned master key's signature")
        td = os.path.join(d, "tasks", "t-selftest01")
        os.makedirs(os.path.join(td, "files"))
        open(os.path.join(td, "files", "sheet.md"), "w").write("# s\n")
        json.dump(task, open(os.path.join(td, "task.json"), "w"))
        r = subprocess.run([sys.executable, os.path.join(HERE, "sample_runner.py"), td])
        out = json.load(open(os.path.join(td, "result.json")))
        res = q.make_result("t-selftest01", "a" * 64, out["outcome"], out["steps"], out["findings"])
        step(r.returncode == 0 and res["outcome"] == "pass" and len(res["result_hash"]) == 64, "the sample runner gives a coded result")
        step(refused(lambda: q.make_result("t-selftest01", "a" * 64, "pass", [], [{"code": "free text is not a code"}]), "not_coded"),
             "free text in a result is refused before anything is sent")
        seq = q.SeqStore(os.path.join(d, "seq.json"))
        e1, e2 = q.seal(key, "announce", {}, seq), q.seal(key, "announce", {}, seq)
        step(e1["nonce"] != e2["nonce"] and e2["seq"] > e1["seq"], "every announce is a new signed envelope (new nonce, growing sequence number)")
    except Exception as e:
        step(False, "self-test stopped: %s %s" % (type(e).__name__, str(e)[:120]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("RESULT: %s (client self-test, %d of %d steps)" % ("PASS" if all(RES) else "FAIL", sum(RES), len(RES)))
    sys.exit(0 if all(RES) else 1)

if __name__ == "__main__":
    main()
