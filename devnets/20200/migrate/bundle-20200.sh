#!/usr/bin/env bash
# bundle-20200.sh: pack net 20200 (stopped) for the Mac mini. Run in WSL Ubuntu.
# Output: ~/net20200-bundle.tar.gz on the WSL disk (C: is nearly full).
# Copy it off from Windows Explorer at: \wsl.localhost\Ubuntu\home\harsh\
set -e
cd ~
pgrep -f "pq-devnet2/n[0-9]" >/dev/null && { echo "nodes still running: stop them first"; exit 1; }
OUT=$HOME/net20200-bundle.tar.gz
tar --exclude='*/build.log' -czf "$OUT" \
  pq-devnet2 \
  pq-devnet/bin/XDC \
  OLDXDC-pq/build/bin/XDC \
  geth-pq/build/bin/geth \
  erigon-pq/build/bin/erigon \
  iwiml-20116/run.sh \
  XDPoSChain-pq OLDXDC-pq geth-pq erigon-pq
ls -lh "$OUT"
(cd ~ && sha256sum net20200-bundle.tar.gz > net20200-bundle.tar.gz.sha256)
cat "$OUT.sha256"
