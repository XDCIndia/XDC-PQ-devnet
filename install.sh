#!/usr/bin/env bash
# One-line installer for the XDC post-quantum devnet tool (xpq).
#
#   curl -fsSL https://raw.githubusercontent.com/XDCIndia/XDC-PQ-devnet/main/install.sh | bash
#   curl -fsSL https://raw.githubusercontent.com/XDCIndia/XDC-PQ-devnet/main/install.sh | bash -s -- --up
#   curl -fsSL .../install.sh | bash -s -- --up --chain-id 7777 --masternodes 4 --explorer
#   curl -fsSL .../install.sh | bash -s -- --join 20200          # follow an existing network
#
# Downloads the repo to ~/xdc-pq-devnet (XPQ_DIR overrides), fetches Go if it is
# missing or too old, builds the PQ XDC client, and with --up opens the guided
# setup (./xpq new), or with --chain-id starts the network directly. Needs git, curl and python3. Linux and macOS;
# on Windows use install.ps1 (PowerShell) or run this inside WSL.
set -euo pipefail

REPO_URL=${XPQ_REPO:-https://github.com/XDCIndia/XDC-PQ-devnet.git}
DIR=${XPQ_DIR:-$HOME/xdc-pq-devnet}
GO_VERSION=${XPQ_GO_VERSION:-1.26.11}
ORIG_ARGS="$*"
UP=0; UP_ARGS=(); JOIN=""; JOIN_ARGS=()
while [ $# -gt 0 ]; do
  case $1 in
    --up) UP=1; shift ;;
    --join) JOIN=$2; shift 2 ;;
    --role|--client|--bootnodes) JOIN_ARGS+=("$1" "$2"); shift 2 ;;
    --explorer) UP_ARGS+=("$1"); shift ;;
    --masternodes|--chain-id|--scheme) UP_ARGS+=("$1" "$2"); shift 2 ;;
    --dir) DIR=$2; shift 2 ;;
    *) echo "install.sh: unknown option $1" >&2; exit 1 ;;
  esac
done

say() { printf '\033[1m==> %s\033[0m\n' "$*"; }
die() { echo "install.sh: $*" >&2; exit 1; }

for t in git curl python3; do command -v $t >/dev/null || die "$t is required (install it and re-run)"; done
case "$(uname -s)" in
  Linux) OS=linux ;;
  Darwin) OS=darwin ;;
  MINGW*|MSYS*|CYGWIN*)
    # Git Bash / MSYS on Windows: run the real installer inside WSL instead.
    command -v wsl.exe >/dev/null || die "on Windows this needs WSL: run 'wsl --install -d Ubuntu' in an admin PowerShell"
    distro=$(wsl.exe -l -q 2>/dev/null | tr -d '\000\r' | grep -E '^(Ubuntu|Debian)' | head -1)
    [ -n "$distro" ] || die "no Ubuntu/Debian distribution in WSL: run 'wsl --install -d Ubuntu' in an admin PowerShell"
    echo "install.sh: Windows detected, continuing inside WSL ($distro)"
    exec wsl.exe -d "$distro" -- bash -lc "curl -fsSL https://raw.githubusercontent.com/XDCIndia/XDC-PQ-devnet/main/install.sh | bash -s -- $ORIG_ARGS"
    ;;
  *) die "unsupported OS $(uname -s): use Linux, macOS, or WSL on Windows" ;;
esac
case "$(uname -m)" in x86_64|amd64) ARCH=amd64 ;; arm64|aarch64) ARCH=arm64 ;; *) die "unsupported CPU $(uname -m)" ;; esac

say "Getting XDC-PQ-devnet into $DIR"
if [ -d "$DIR/.git" ]; then git -C "$DIR" pull -q --ff-only || say "could not update $DIR (local changes?), using it as is"
else git clone -q "$REPO_URL" "$DIR"; fi
cd "$DIR"

go_ok() { # go >= 1.26 ?
  command -v go >/dev/null || return 1
  local v; v=$(go env GOVERSION 2>/dev/null | sed 's/^go//')
  [ "$(printf '%s\n1.26\n' "$v" | sort -V | head -1)" = 1.26 ]
}
if ! go_ok; then
  if [ -x .xpq/go/bin/go ]; then export PATH=$DIR/.xpq/go/bin:$PATH
  else
    say "Downloading Go $GO_VERSION ($OS/$ARCH) into $DIR/.xpq/go"
    mkdir -p .xpq
    curl -fL --progress-bar "https://go.dev/dl/go${GO_VERSION}.${OS}-${ARCH}.tar.gz" | tar -xz -C .xpq
    export PATH=$DIR/.xpq/go/bin:$PATH
  fi
fi
export GOTOOLCHAIN=local
say "Using $(go version)"

if [ -x .xpq/bin/xdc ]; then say "PQ XDC client already built (.xpq/bin/xdc)"
else say "Building the PQ XDC client (1-3 minutes)"; ./xpq build xdc; fi

if [ -n "$JOIN" ]; then
  say "Joining network $JOIN as a follower"
  ./xpq join --network "$JOIN" ${JOIN_ARGS[@]+"${JOIN_ARGS[@]}"}
  exit 0
fi

if [ "$UP" = 1 ]; then
  case " ${UP_ARGS[*]-} " in
    *" --chain-id "*) say "Starting the PQ network"; ./xpq up ${UP_ARGS[@]+"${UP_ARGS[@]}"} ;;
    *) if { : < /dev/tty; } 2>/dev/null; then say "Guided setup"; ./xpq new < /dev/tty
       else die "--up without a terminal needs --chain-id ID"; fi ;;
  esac
fi

cat <<EOF

Installed in $DIR. Next:
  cd $DIR
  ./xpq new                                    # guided setup: signatures, chain id, nodes (arrow keys)
  ./xpq up --chain-id 7777 --masternodes 4     # or the same without menus
  ./xpq explorer start                         # block explorer at http://127.0.0.1:8090
  ./xpq status                                 # heights, peers, QC type per node
  ./xpq add --client geth --role archive       # grow it: xdc|oldxdc|geth|erigon as masternode|full|archive|rpc
  ./xpq down                                   # stop everything (./xpq start resumes)
  ./xpq help                                   # all commands
EOF
