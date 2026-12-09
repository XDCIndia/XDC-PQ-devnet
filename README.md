# pq-devents

Post-quantum (ML-DSA) consensus for XDPoS 2.0: client patches and the devnets that run them.

Votes, timeouts, QCs and TCs are signed with ML-DSA-44 (cloudflare/circl) from a PQ fork block onward.
ML-DSA has no public-key recovery, so QCs/TCs carry a signer bitmap and each masternode registers its
PQ public key (with proof of possession) in an on-chain registry at `0x…5051`, injected at the gap
block two epochs before the fork. Full design: [docs/pq-consensus-design.md](docs/pq-consensus-design.md).

## Layout

| Path | What |
|---|---|
| `docs/pq-consensus-design.md` | Design doc (§14 lists where the code departs from it) |
| `clients/xdposchain-pq.patch` | XinFinOrg/XDPoSChain, base 03a7b9fcc (main, 2026-11-28). Includes the miner coinbase fix (V1 sealer paid fees to `GetOwner(0x0)`) |
| `clients/oldxdc-pq.patch` | Legacy XDC 2.x (base 0648a96). Also reads genesis `tip*` fork fields instead of mainnet constants. Needs `godebug randseednop=0` |
| `clients/geth-pq.patch` | XDCIndia/go-ethereum 58b2b042b (1.17.10-xdc.21) |
| `clients/erigon-pq.patch` | XDCIndia erigon 81fd8a2 |
| `devnets/20199/` | 9-node PQ-XDC net: `pqnet.sh setup\|start\|register\|status\|stop`, `pqcheck.sh`, `follow.sh` |
| `devnets/20200/` | Mixed-client PQ net (XDC + oldxdc + geth + erigon masternodes/followers): `pqmix.sh`, `gethnode.sh`, `erigonnode.sh`, `migrate/` (move to another host) |

Each patch starts with its base commit. Apply with `git apply <patch>` on that commit.

## Running a devnet

1. Build the patched client (Go ≥ 1.25 for circl).
2. `./pqnet.sh setup` (wipes data) then `./pqnet.sh start`.
3. Register PQ keys with `./pqnet.sh register` **after Constantinople (block 1800) and before the PQ gap block (3150)**.
   Without registered keys the chain halts at the end of that epoch (no eligible masternodes).
4. `pqcheck.sh` confirms QCs are ML-DSA (extraData ≈ n × 2,420 B + bitmap).

Results: 20199 ran 9/9 PQ masternodes through block 4600 at ~1.0 s blocks; 20200 had oldxdc and geth sealing as PQ masternodes alongside XDC.

## Not in this repo

Keys, passwords, chain data and logs. Scripts read the ethstats secret from a local file at runtime.
Ports of xOneRS, xOneGo and reth live on the Mac mini that hosts net 20200 and are not included yet.
