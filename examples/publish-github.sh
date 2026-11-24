#!/bin/bash
# publish-github.sh NAME BARE_REPO_PATH
#
# A ready publish command for QNX_PUBLISH_CMD (the same file in the master and in the client skill).
# It makes a new PUBLIC repository NAME on GitHub (or on a host with the same REST API), pushes the
# branches of the local bare repository BARE_REPO_PATH to it and prints the https clone URL as its LAST
# line. That URL is the only thing the caller takes from this script.
#
# Phase A2 use (a real git host). In the lab (phase A1) leave QNX_PUBLISH_CMD empty: local bare
# repositories stand in for the git host. This script was proven against a stand-in of the API only.
#
# Settings (put them into config.env; run.sh / tool.sh hand them to this script):
#   QNX_GIT_TOKEN_FILE   REQUIRED. The file that holds the token of the git host, one line. A plain file
#                        of this user, mode 600 (or 400). The token is read from this file only: it is
#                        never printed, never part of a URL, never on a command line, never in a log.
#                        GitHub: a token that may create public repositories and push to them (classic:
#                        scope public_repo; fine-grained: Administration and Contents, read and write).
#                        Best: a token of an account that is used for these temp repos only.
#   QNX_GIT_ORG          make the repository in this organisation (default: the token's own account)
#   QNX_GIT_API          default https://api.github.com
#   QNX_GIT_BASE         default https://github.com (where the repository is pushed to and cloned from)
#
# Exit code 0 and the URL as the last line, or an exit code that is not 0 and words on stderr (the caller
# then reports `publish_failed` and shows none of this output). A repository that was made but could not
# be filled is removed again when the token may do that.
set +x          # never trace: a traced shell would print what it reads
set -u
umask 077
say() { echo "publish-github: $*" >&2; }
die() { say "$*"; exit 1; }

[ $# -eq 2 ] || die "usage: publish-github.sh NAME BARE_REPO_PATH"
NAME="$1"; BARE="$2"
[[ "$NAME" =~ ^[a-z0-9][a-z0-9-]{7,99}$ ]] || die "NAME is not a temp repo name (lower case letters, digits and '-', 8 to 100 characters)"
[ -d "$BARE/objects" ] && [ -d "$BARE/refs" ] || die "BARE_REPO_PATH is not a bare git repository"
API="${QNX_GIT_API:-https://api.github.com}"; API="${API%/}"
BASE="${QNX_GIT_BASE:-https://github.com}"; BASE="${BASE%/}"
ORG="${QNX_GIT_ORG:-}"
PY="${QNX_PYTHON:-python3}"
TF="${QNX_GIT_TOKEN_FILE:-}"

# ---- the token file: a plain file of this user, mode 600 or 400, one line ----
[ -n "$TF" ] || die "QNX_GIT_TOKEN_FILE is not set: name the file that holds the token of your git host (mode 600)"
[ -f "$TF" ] && [ ! -L "$TF" ] || die "the token file named by QNX_GIT_TOKEN_FILE is not there (or is a link): put the token into a plain file, mode 600"
[ "$(stat -c %u "$TF")" = "$(id -u)" ] || die "the token file must belong to the user that runs this script"
case "$(stat -c %a "$TF")" in
  600|400) ;;
  *) die "the token file must be mode 600 (chmod 600 on it); it is not read as it is" ;;
esac
[ "$(grep -c . "$TF")" = "1" ] && ! grep -q '[[:space:]"\\]' "$TF" || die "the token file must hold the token on one line and nothing else"

# ---- the token goes only to https, or to a stand-in on this node's own loopback (the lab) ----
case "$API" in
  https://*) PROTO="=https" ;;
  http://127.0.0.1:*|http://localhost:*) PROTO="=http" ;;
  *) die "QNX_GIT_API must begin with https:// (the token is never sent in the clear)" ;;
esac
case "$BASE" in
  https://*|/*) ;;
  *) die "QNX_GIT_BASE must begin with https://" ;;
esac
[[ -z "$ORG" || "$ORG" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$ ]] || die "QNX_GIT_ORG is not a name"

TMP="$(mktemp -d "${TMPDIR:-/tmp}/qnx-publish.XXXXXX")" || die "no temporary directory"
trap 'rm -rf "$TMP"' EXIT

# api METHOD PATH [JSON_BODY]: prints the HTTP status; the answer is in $TMP/answer. The token reaches curl
# through its standard input (a config line), never through an argument or the environment.
api() {
  local method="$1" path="$2" body="${3:-}" args
  args=(-sS -o "$TMP/answer" -w '%{http_code}' --max-time 60 --proto "$PROTO" --max-redirs 0 -X "$method"
        -H 'Accept: application/vnd.github+json' -H 'X-GitHub-Api-Version: 2022-11-28' -H 'User-Agent: qnx-temp-repo'
        --config -)
  [ -n "$body" ] && args+=(-H 'Content-Type: application/json' --data "$body")
  : > "$TMP/answer"
  printf 'header = "Authorization: Bearer %s"\n' "$(<"$TF")" | curl "${args[@]}" "$API$path" 2>"$TMP/curl.err" || echo 000
}
field() {       # field NAME: one text field of the JSON answer ('' when it is not there)
  "$PY" -c 'import json,sys
try:
    v = json.load(open(sys.argv[1])).get(sys.argv[2], "")
    print(v if isinstance(v, str) else "")
except Exception:
    print("")' "$TMP/answer" "$1" 2>/dev/null
}

# ---- 1. make the PUBLIC repository ----
if [ -n "$ORG" ]; then where="/orgs/$ORG/repos"; else where="/user/repos"; fi
code="$(api POST "$where" "{\"name\": \"$NAME\", \"private\": false, \"auto_init\": false, \"has_issues\": false, \"has_wiki\": false, \"has_projects\": false, \"description\": \"qnx temp repo (public by design, removed after its task)\"}")"
code="${code: -3}"
if [ "$code" != "201" ]; then
  case "$code" in
    000) die "the git host could not be reached ($(head -c 160 "$TMP/curl.err" | tr '\n' ' '))" ;;
    401|403) die "the git host refused the token (HTTP $code): is it valid, and may it create public repositories?" ;;
    422) die "the git host refused the repository (HTTP 422: a repository of this name is there already?)" ;;
    *) die "the git host answered HTTP $code to the creation of the repository: $(field message | head -c 160)" ;;
  esac
fi
FULL="$(field full_name)"
[[ "$FULL" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,99}/[a-z0-9][a-z0-9-]{7,99}$ ]] && [ "${FULL#*/}" = "$NAME" ] || die "the git host's answer does not name the new repository"
URL="$BASE/$FULL.git"

# ---- 2. push the branches. git gets the token from a helper that reads the file; it is in no URL ----
helper='!f() { test "$1" = get && printf "username=x-access-token\npassword=%s\n" "$(cat "$QNX_GIT_TOKEN_FILE")"; }; f'
if ! GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 GIT_ASKPASS= SSH_ASKPASS= QNX_GIT_TOKEN_FILE="$TF" \
     git -C "$BARE" -c credential.helper= -c "credential.helper=$helper" -c core.hooksPath=/dev/null \
         push -q "$URL" 'refs/heads/*:refs/heads/*' >/dev/null 2>"$TMP/push.err"; then
  code="$(api DELETE "/repos/$FULL")"                     # do not leave an empty public repository behind
  die "the push to the new repository failed ($(tail -c 200 "$TMP/push.err" | tr '\n' ' ')); the repository was $([ "${code: -3}" = "204" ] && echo removed again || echo "NOT removed (HTTP ${code: -3}): remove $FULL by hand")"
fi

# ---- 3. the clone URL, as the LAST line ----
say "made the PUBLIC repository $FULL"
echo "$URL"
