#!/usr/bin/env bash
# mac-start-20200.sh: run INSIDE the OrbStack amd64 Ubuntu machine on the Mac mini,
# from the folder holding net20200-bundle.tar.gz.
set -e
sudo apt-get update -qq && sudo apt-get install -y -qq python3 curl >/dev/null
sha256sum -c net20200-bundle.tar.gz.sha256 2>/dev/null || echo "(no checksum check)"
tar -xzf net20200-bundle.tar.gz -C ~
cd ~/pq-devnet2
sed -i 's#df --output=avail -BG /mnt/c#df --output=avail -BG /#; s#df -h /mnt/c#df -h /#' pqmix.sh
./pqmix.sh start
./gethnode.sh start
sleep 30; ./pqmix.sh status
