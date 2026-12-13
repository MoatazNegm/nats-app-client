#!/bin/bash
# unpublish-github.sh NAME URL
#
# A ready unpublish command (the same file in the master and in the client skill): removes the temp
# repository NAME, whose clone URL is URL, from GitHub (or from a host with the same REST API).
# Master: set QNX_UNPUBLISH_CMD to this script; `master_repo.py rm --repo-id r-...` then runs it as
# `CMD NAME URL`, and (1.3.0) the master service runs it for a files repo (f-...) once the client confirmed it
# got the files (or the task was withdrawn, refused or expired). Client (1.3.0): set QNX_UNPUBLISH_CMD to this
# script; the client runs it for its result repo once the master says it has fetched it (notice repo_received).
#
# It removes ONLY a temp repo: NAME must be `r-` or `f-` and 32 hex characters, and URL must be exactly
# <QNX_GIT_BASE>/<owner>/<NAME>.git. Nothing else can be removed with it.
#
# Settings (config.env): QNX_GIT_TOKEN_FILE (REQUIRED: plain file of this user, mode 600; the token must
# be allowed to delete repositories: classic scope delete_repo, fine-grained Administration read and
# write), QNX_GIT_API (default https://api.github.com), QNX_GIT_BASE (default https://github.com).
# The token is never printed, never part of a URL, never on a command line.
# Exit code 0: the repository is gone (also when it was gone already). Otherwise words on stderr.
set +x
set -u
umask 077
say() { echo "unpublish-github: $*" >&2; }
die() { say "$*"; exit 1; }

[ $# -eq 2 ] || die "usage: unpublish-github.sh NAME URL"
NAME="$1"; URL="$2"
API="${QNX_GIT_API:-https://api.github.com}"; API="${API%/}"
BASE="${QNX_GIT_BASE:-https://github.com}"; BASE="${BASE%/}"
TF="${QNX_GIT_TOKEN_FILE:-}"
[[ "$NAME" =~ ^[rf]-[0-9a-f]{32}$ ]] || die "NAME is not a temp repo name (r- or f- and 32 hex characters): nothing is removed"
case "$URL" in
  "$BASE"/*/"$NAME".git) OWNER="${URL#"$BASE"/}"; OWNER="${OWNER%/"$NAME".git}" ;;
  *) die "URL is not $BASE/<owner>/$NAME.git: nothing is removed" ;;
esac
[[ "$OWNER" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$ ]] || die "the owner in URL is not a name: nothing is removed"

[ -n "$TF" ] || die "QNX_GIT_TOKEN_FILE is not set: name the file that holds the token of your git host (mode 600)"
[ -f "$TF" ] && [ ! -L "$TF" ] || die "the token file named by QNX_GIT_TOKEN_FILE is not there (or is a link)"
[ "$(stat -c %u "$TF")" = "$(id -u)" ] || die "the token file must belong to the user that runs this script"
case "$(stat -c %a "$TF")" in
  600|400) ;;
  *) die "the token file must be mode 600 (chmod 600 on it); it is not read as it is" ;;
esac
[ "$(grep -c . "$TF")" = "1" ] && ! grep -q '[[:space:]"\\]' "$TF" || die "the token file must hold the token on one line and nothing else"
case "$API" in
  https://*) PROTO="=https" ;;
  http://127.0.0.1:*|http://localhost:*) PROTO="=http" ;;
  *) die "QNX_GIT_API must begin with https:// (the token is never sent in the clear)" ;;
esac

TMP="$(mktemp -d "${TMPDIR:-/tmp}/qnx-unpublish.XXXXXX")" || die "no temporary directory"
trap 'rm -rf "$TMP"' EXIT
code="$(printf 'header = "Authorization: Bearer %s"\n' "$(<"$TF")" | \
        curl -sS -o "$TMP/answer" -w '%{http_code}' --max-time 60 --proto "$PROTO" --max-redirs 0 -X DELETE \
             -H 'Accept: application/vnd.github+json' -H 'X-GitHub-Api-Version: 2022-11-28' -H 'User-Agent: qnx-temp-repo' \
             --config - "$API/repos/$OWNER/$NAME" 2>"$TMP/curl.err" || echo 000)"
case "${code: -3}" in
  204) say "removed $OWNER/$NAME" ;;
  404) say "$OWNER/$NAME is not there (removed already)" ;;
  000) die "the git host could not be reached ($(head -c 160 "$TMP/curl.err" | tr '\n' ' '))" ;;
  401|403) die "the git host refused the token (HTTP ${code: -3}): may it delete repositories?" ;;
  *) die "the git host answered HTTP ${code: -3}: $OWNER/$NAME was NOT removed" ;;
esac
