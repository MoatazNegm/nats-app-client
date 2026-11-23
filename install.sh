#!/bin/bash
# install.sh (client): python libraries. Safe to run again.
cd "$(dirname "$0")" && . scripts/common.sh
install_pylib
echo "INFO: release hash of this client program: $("$PY" tools/client.py release-hash)"
finish install
