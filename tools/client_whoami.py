#!/usr/bin/env python3
"""client_whoami (app): prints the PUBLIC key, the cid and the broker address of a key file. Never the seed."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qnx_common import die, Refused
from client import load_key_file
try:
    kf, key = load_key_file(sys.argv[1] if len(sys.argv) > 1 else die("usage: client_whoami.py KEYFILE"), False)
    print("public key: %s\ncid: %s\nbroker: %s\nlab key: %s" % (key.pub, key.cid, kf["broker_url"], kf.get("lab", False)))
except Refused as r:
    die(str(r))
