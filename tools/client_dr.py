#!/usr/bin/env python3
"""client_dr: (1.4.0) which master may a client follow (plan "NATS master DR", section 8).

A tenant may have a standby master besides its primary. The client's key file still names ONE master key, the
primary's. The standby's key reaches the client only in a DELEGATION NOTE that the primary signs
({"standby_public_key": UKEY, "serial": N}, kind "delegation", cid "master"). The broker hands the latest note out
in its answer to every announce and sends it down at once when the primary signs a new one
(qnx.c.<cid>.down.delegation). The client keeps the note with the highest serial (delegation.json in its state
directory) and then takes a task or a notice that the standby signed (cid "standby") exactly as one of the primary.
A note with an empty key revokes the standby. With no note, or an expired one, nothing the standby signs is
taken: the client refuses it not_delegated (the primary is never replaced without the primary's own word)."""
import os
from qnx_common import Refused, open_env, read_json, valid_pub, write_json

FILE = "delegation.json"
KIND = "delegation"


def _check(env, primary):
    d = open_env(env, primary, kind=KIND, cid="master")   # the primary's signature, expiry (no replay: kept and reused)
    if not isinstance(d, dict) or set(d) != {"standby_public_key", "serial"} or not isinstance(d["serial"], int) or \
            isinstance(d["serial"], bool) or (d["standby_public_key"] and not valid_pub(str(d["standby_public_key"]))):
        raise Refused("bad_delegation")
    return d


def take(state_dir, primary, env):
    """Keep a delegation note when it is the primary's and newer than the one kept. True when it was kept."""
    d = _check(env, primary)
    path = os.path.join(state_dir, FILE)
    old = read_json(path) or {}
    try:
        old_serial = _check(old, primary)["serial"] if old else 0
    except Refused:
        old_serial = 0                                     # an expired or damaged note gives way to any valid one
    if d["serial"] <= old_serial:
        return False
    write_json(path, env)
    return True


def standby_key(state_dir, primary):
    """The standby's key the primary named in the kept note, or "" (no note, revoked, expired, damaged)."""
    env = read_json(os.path.join(state_dir, FILE))
    if not env:
        return ""
    try:
        return _check(env, primary)["standby_public_key"] or ""
    except Refused:
        return ""


def signer_of(state_dir, primary, env):
    """(public key, cid) to open a master's envelope with: the primary's for cid "master", the delegated standby's
    for cid "standby". Refused not_delegated for the standby with no valid note."""
    cid = env.get("cid") if isinstance(env, dict) else None
    if cid == "standby":
        pub = standby_key(state_dir, primary)
        if not pub:
            raise Refused("not_delegated", "no valid delegation note of the primary names the standby")
        return pub, "standby"
    return primary, "master"
