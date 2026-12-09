#!/usr/bin/env bash
# Fetch the NIST ACVP ML-DSA vectors at a pinned ACVP-Server commit and check their SHA-256.
set -euo pipefail
OUT=${1:-$(dirname "$0")/vectors}
C=c719d09ba78c58c8a2083f0967c23fafb2e088bc
mkdir -p "$OUT"
for d in ML-DSA-keyGen-FIPS204 ML-DSA-sigGen-FIPS204 ML-DSA-sigVer-FIPS204; do
  [ -f "$OUT/$d.json" ] || curl -fsSL -o "$OUT/$d.json" "https://raw.githubusercontent.com/usnistgov/ACVP-Server/$C/gen-val/json-files/$d/internalProjection.json"
done
cd "$OUT" && sha256sum -c - <<'SUM'
d4f2771fcb883f8cb77503b6e10416b0e2d4f7c20f5cd4998fa387a3b8ac9c8c  ML-DSA-keyGen-FIPS204.json
ba88872cab864233a00a440bd8702fc6592ab28c46f556d608c82e36a6b0d3b6  ML-DSA-sigGen-FIPS204.json
4854f7925098fab1a5d934ad9d18c7173588257fded326749977630d5fe9173a  ML-DSA-sigVer-FIPS204.json
SUM
