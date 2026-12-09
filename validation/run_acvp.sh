#!/usr/bin/env bash
# Run the NIST ACVP ML-DSA-44 vectors through every signature library our clients use,
# plus an independent implementation. Results go to $OUT (default ./out) as JSON.
#   circl v1.6.5  XDPoSChain, legacy XDC, geth, xOneGo      (needs Go >= 1.26)
#   circl v1.6.3  erigon
#   fips204 0.5.0 xOneRS                                    (needs cargo)
#   dilithium-py  independent pure-Python FIPS 204          (needs python3 -m venv)
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd); OUT=${OUT:-$H/out}; W=${WORK:-$H/.work}
mkdir -p "$OUT" "$W"
"$H/fetch_vectors.sh" "$W/vectors"
for v in v1.6.5 v1.6.3; do
  D=$W/circl-$v; mkdir -p "$D"; cp "$H/acvp/go/main.go" "$D/"
  ( cd "$D"; [ -f go.mod ] || go mod init acvpcircl >/dev/null 2>&1
    go mod edit -require=github.com/cloudflare/circl@$v; go mod tidy >/dev/null 2>&1; go build -o acvp-circl . )
  "$D/acvp-circl" "$W/vectors" | tee "$OUT/result-circl-$v.json"
done
if command -v cargo >/dev/null; then
  ( cd "$H/acvp/rust" && cargo build -q --release --target-dir "$W/rust-target" )
  "$W/rust-target/release/acvp-fips204" "$W/vectors" | tee "$OUT/result-fips204.json"
else echo "cargo not found: skipping fips204"; fi
[ -x "$W/venv/bin/python" ] || { python3 -m venv "$W/venv" && "$W/venv/bin/pip" install -q dilithium-py pycryptodome; }
"$W/venv/bin/python" "$H/acvp/acvp_py.py" "$W/vectors" | tee "$OUT/result-dilithiumpy.json"
