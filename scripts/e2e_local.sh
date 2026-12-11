#!/usr/bin/env bash
# Hearthboard end to end run against a LOCAL gnodev node. No public network,
# no faucet, no real funds. Dev keys only, kept in a throwaway key home.
#
#   GNO_BIN=/path/to/bin ./scripts/e2e_local.sh        (run from the hearthboard dir)
#
# Needs: gno repo checked out (GNOROOT), built gnodev and gnokey in GNO_BIN.
# Writes the full transcript to e2e_output.txt next to the script's parent dir.
set -u

GNO_BIN="${GNO_BIN:-/workspace/gno-work/bin}"
export GNOROOT="${GNOROOT:-/workspace/gno-work/gno}"
PKG_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PKGPATH="${PKGPATH:-gno.land/r/g1mfz697cv7jsysms42gfgklsrjrgszj0x3wx52y/hearthboard}"   # local path; on a shared net use gno.land/r/<g1addr>/hearthboard
RPC="127.0.0.1:26657"
WEB="127.0.0.1:8888"
WORK="$(mktemp -d /tmp/hearthboard-e2e.XXXXXX)"
KEYHOME="$WORK/keys"; NODEHOME="$WORK/node"; LOG="$WORK/gnodev.log"
OUT="$PKG_DIR/e2e_output.txt"
PASS="devpass1234"   # throwaway password for throwaway local keys
GK="$GNO_BIN/gnokey"
FAILS=0

exec > >(tee "$OUT") 2>&1

section() { printf '\n==== %s ====\n' "$*"; }
say()     { printf '%s\n' "$*"; }

cleanup() { [ -n "${NODE_PID:-}" ] && kill "$NODE_PID" 2>/dev/null; rm -rf "$WORK"; }
trap cleanup EXIT

mkdir -p "$KEYHOME" "$NODEHOME"
section "Start local gnodev (chain id dev, rpc $RPC)"
( cd "$PKG_DIR" && exec "$GNO_BIN/gnodev" local -home "$NODEHOME" -no-watch -web-listener "$WEB" ) >"$LOG" 2>&1 &
NODE_PID=$!
for _ in $(seq 1 60); do grep -q "node is ready" "$LOG" 2>/dev/null && break; sleep 1; done
grep -q "node is ready" "$LOG" || { say "gnodev did not start"; cat "$LOG"; exit 1; }
say "gnodev ready, realm preloaded: $PKGPATH"

MNEMONIC="$(sed -n 's/.*mnemonic="\([^"]*\)".*/\1/p' "$LOG" | head -1)"
section "Create local dev keys"
printf '%s\n%s\n%s\n' "$MNEMONIC" "$PASS" "$PASS" | "$GK" add -recover poster -home "$KEYHOME" -insecure-password-stdin >/dev/null 2>&1
for k in worker arbiter other; do printf '%s\n%s\n' "$PASS" "$PASS" | "$GK" add "$k" -home "$KEYHOME" -insecure-password-stdin >/dev/null 2>&1; done
addr() { "$GK" list -home "$KEYHOME" 2>/dev/null | sed -n "s/^[0-9]*\. $1 .*addr: \(g1[a-z0-9]*\).*/\1/p"; }
POSTER=$(addr poster); WORKER=$(addr worker); ARBITER=$(addr arbiter); OTHER=$(addr other)
say "poster  $POSTER (default dev account, premined)"
say "worker  $WORKER"
say "arbiter $ARBITER"
say "other   $OTHER"
REALM_ADDR=""

COMMON=(-remote "$RPC" -chainid dev -gas-fee 1000000ugnot -gas-wanted 100000000 -broadcast -insecure-password-stdin -home "$KEYHOME")

# call KEY FUNC [SEND] ARGS...   (SEND like 5000000ugnot, or - for none)
call() {
  local key="$1" fn="$2" send="$3"; shift 3
  local args=() a
  for a in "$@"; do args+=(-args "$a"); done
  local sendflag=(); [ "$send" != "-" ] && sendflag=(-send "$send")
  printf '\n$ gnokey maketx call -pkgpath %s -func %s %s%s [as %s]\n' "$PKGPATH" "$fn" \
    "$( [ "$send" != "-" ] && echo "-send $send " )" "$(printf '%q ' "$@")" "$key"
  local res; res=$(printf '%s\n' "$PASS" | "$GK" maketx call -pkgpath "$PKGPATH" -func "$fn" "${sendflag[@]}" "${args[@]}" "${COMMON[@]}" "$key" 2>&1)
  if echo "$res" | grep -q '^OK!'; then
    say "  -> OK  ($(echo "$res" | grep -m1 'GAS USED' | tr -s ' ')$(echo "$res" | grep -m1 'STORAGE FEE' | tr -s ' ' | sed 's/^/, /'))"
    LAST_RES="$res"; return 0
  fi
  local msg; msg=$(echo "$res" | sed -n 's/.*format:"\([^"]*\)".*/\1/p' | head -1)
  [ -z "$msg" ] && msg=$(echo "$res" | grep -m1 -iE 'panic|error' )
  say "  -> ABORT: $msg"
  LAST_RES="$res"; return 1
}
# expect_ok / expect_abort wrap call and count surprises
expect_ok()    { call "$@" || { say "  !! expected success"; FAILS=$((FAILS+1)); }; }
expect_abort() { call "$@" && { say "  !! expected abort"; FAILS=$((FAILS+1)); } || true; }

balance() { "$GK" query "bank/balances/$1" -remote "$RPC" 2>/dev/null | sed -n 's/^data: "\(.*\)"/\1/p'; }
show_balances() {
  say "  balances: poster=$(balance $POSTER) worker=$(balance $WORKER) arbiter=$(balance $ARBITER) other=$(balance $OTHER) realm=$(balance $REALM_ADDR)"
}
render() { "$GK" query vm/qrender -data "$PKGPATH:$1" -remote "$RPC" 2>/dev/null | sed -n '/^data:/,$p' | sed '1s/^data: //'; }
expect_equal() { # label got want
  if [ "$2" = "$3" ]; then say "  check OK: $1 = $3"; else say "  !! check FAILED: $1 got '$2' want '$3'"; FAILS=$((FAILS+1)); fi
}

section "Fund local accounts (dev poster sends 50 GNOT each; local chain only)"
for who in worker arbiter other; do
  printf '%s\n' "$PASS" | "$GK" maketx send -send 50000000ugnot -to "$(addr $who)" "${COMMON[@]}" poster 2>&1 | grep -m1 -E '^OK!' | sed "s/^/  $who funded: /"
done

section "Scenario A: happy path with tags and arbiter, worker reputation"
expect_ok poster Post 5000000ugnot "Write the README" "Explain what Hearthboard is and how to run it" "docs, writing" 200 "$ARBITER"
# the realm account: sender of the Post minus nothing; derive from bank query of the realm address printed in the event
REALM_ADDR=$(echo "$LAST_RES" | sed -n 's/.*"to":"\(g1[a-z0-9]*\)".*/\1/p' | head -1)
say "  realm account: $REALM_ADDR"
show_balances
expect_equal "realm holds the escrow" "$(balance $REALM_ADDR)" "5000000ugnot"
expect_abort poster Claim - 1
expect_ok worker Claim - 1
expect_abort other Submit - 1 "https://example.com/not-mine"
expect_ok worker Submit - 1 "https://example.com/readme-pr"
expect_abort worker Approve - 1
expect_ok poster Approve - 1
show_balances
expect_equal "realm balance after payout" "$(balance $REALM_ADDR)" ""
say; say "Bounty 1 page:"; render 1
say; say "Worker profile:"; render "profile/$WORKER"

section "Scenario B: reject with reason, resubmit, approve"
expect_ok other Post 3000000ugnot "Add a CI script" "Run gno test and gno lint" "ci,gno" 200 ""
expect_ok worker Claim - 2
expect_ok worker Submit - 2 "https://example.com/ci-v1"
expect_ok other Reject - 2 "lint step is missing"
expect_ok worker Submit - 2 "https://example.com/ci-v2"
expect_ok other Approve - 2
show_balances

section "Scenario C: cancel and refund an unclaimed bounty; refund after a missed deadline"
expect_ok poster Post 2000000ugnot "Translate the README" "German please" "docs,i18n" 200 ""
expect_ok poster Cancel - 3
expect_abort poster Cancel - 3
say "  (second cancel refused: no double refund)"
expect_ok poster Post 1500000ugnot "Quick fix" "tiny job, tiny deadline" "fix" 3 ""
expect_ok worker Claim - 4
expect_abort poster Cancel - 4
say "  (deadline not reached yet; advance a few blocks)"
for i in 1 2 3; do printf '%s\n' "$PASS" | "$GK" maketx send -send 1ugnot -to "$OTHER" "${COMMON[@]}" poster >/dev/null 2>&1; done
expect_abort worker Submit - 4 "https://example.com/too-late"
expect_ok poster Cancel - 4
show_balances

section "Scenario D: dispute resolved by the arbiter in favour of the poster"
expect_ok poster Post 4000000ugnot "Audit the escrow" "Read the realm and report issues" "security" 200 "$ARBITER"
expect_ok worker Claim - 5
expect_ok worker Submit - 5 "https://example.com/audit"
expect_ok poster Dispute - 5
expect_abort poster Approve - 5
expect_abort worker Finalize - 5
expect_abort other Resolve - 5 true
expect_ok arbiter Resolve - 5 false
show_balances
expect_equal "realm balance after scenarios A to D" "$(balance $REALM_ADDR)" ""

section "Scenario E: leave live bounties on the board (one open, one in progress)"
expect_ok other Post 8000000ugnot "Design a logo for the board" "Simple flat logo, SVG" "design" 500 ""
expect_ok poster Post 2500000ugnot "Add GRC20 support" "Allow escrow in a GRC20 token, not only GNOT" "gno,grc20" 500 "$ARBITER"
expect_ok worker Claim - 7
show_balances
expect_equal "realm holds both open escrows" "$(balance $REALM_ADDR)" "10500000ugnot"

section "Board, filters and pages as the chain renders them"
say "--- board (page 1)"; render ""
say; say "--- tag filter: docs"; render "?tag=docs"
say; say "--- status filter: paid"; render "?status=paid"
say; say "--- tags page"; render "tags"
say; say "--- poster profile"; render "profile/$POSTER"
say; say "--- bounty 5 (disputed then refunded)"; render 5

section "gnoweb (browser view) reachable on http://$WEB"
code=$(curl -s -o /dev/null -w '%{http_code}' "http://$WEB/r/g1mfz697cv7jsysms42gfgklsrjrgszj0x3wx52y/hearthboard"); say "  GET /r/g1mfz697cv7jsysms42gfgklsrjrgszj0x3wx52y/hearthboard -> $code"

if [ -n "${CAPTURE:-}" ]; then
  section "Capture browser screenshots of gnoweb (headless Chrome, localhost only)"
  python3 "$PKG_DIR/scripts/capture_demo.py" "http://$WEB" "$PKG_DIR/demo/shots" "$POSTER" "$WORKER" || say "  (capture skipped or failed)"
fi

section "Result"
if [ "$FAILS" -eq 0 ]; then say "ALL E2E CHECKS PASSED"; else say "E2E FAILED: $FAILS unexpected results"; fi
exit "$FAILS"
