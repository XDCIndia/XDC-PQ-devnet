# Validation: NIST FIPS 204 vectors and live PQ consensus signatures

Reproducible evidence that the post-quantum parts of these devnets do what they claim, in the format
of the xOne devnet report of 8 Dec 2026. Results of the 2026-12-09 run, with the full report, are in
[results/2026-12-09](results/2026-12-09/).

| Check | Script | 2026-12-09 result |
|---|---|---|
| NIST ACVP ML-DSA-44 through circl v1.6.5 (XDPoSChain, legacy XDC, geth, xOneGo) | `run_acvp.sh` | 85 / 85 |
| … through circl v1.6.3 (erigon) | `run_acvp.sh` | 85 / 85 |
| … through fips204 0.5.0 (xOneRS), incl. hedged signatures reproduced exactly | `run_acvp.sh` | 100 / 100 |
| … through dilithium-py (independent implementation) | `run_acvp.sh` | 175 / 175 |
| Live PQ certificates verified with no client code (net 20200) | `verify_live.py` | 295 / 295 QCs, 1,402 / 1,402 signatures, 28 key epochs |
| Same block on every client | `verify_live.py` | 301 / 301 (3 clients), 251 / 251 (4 incl. erigon) |
| Tampered real votes rejected | `verify_live.py` | 180 / 180 |
| Tampered / wrong-chain PQ transactions rejected by a live node | `pq_tx_negative.py` | 7 / 7, replay refused |

Vectors: official usnistgov/ACVP-Server files at commit c719d09ba78c, SHA-256 checked by
`fetch_vectors.sh`. Our consensus uses the pure interface with a context string and deterministic
signing; every library passed those cases in full.

## Run it

```bash
./run_acvp.sh                                   # all libraries vs NIST (Go >= 1.26, cargo, python3-venv)
python3 verify_live.py --rpc http://127.0.0.1:41101 [--rpc <other client> ...] --from 4000 --max 300
python3 pq_tx_negative.py --rpc http://127.0.0.1:41101 --key ../.xpq/pqkeys/alice.key --to-key ../.xpq/pqkeys/bob.key
PQVAL_DIR=out python3 report.py report.pdf      # rebuild the PDF from result JSONs (reportlab)
```

`verify_live.py` needs `dilithium-py` and `pycryptodome` and uses only read-only RPC: blocks,
`eth_call` on the PQ key registry at each gap block, and `XDPoS_getMasternodesByNumber`. Point
several `--rpc` flags at different clients to check they hold the same blocks.

Limits: devnets of 5–6 masternodes; ACVP passes are not CAVP/CMVP certificates; nothing is audited.
