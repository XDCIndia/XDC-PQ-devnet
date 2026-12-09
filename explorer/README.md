# Explorer: dora for XDPoS devnets

Every devnet in this repo can be browsed in [dora](https://github.com/ethpandaops/dora), the
Ethereum beacon-chain explorer, through the XDPoS adapter at
[XDCIndia/dora](https://github.com/XDCIndia/dora) (branch `xdpos-pq-devnet`).

```
XDC node(s) ──JSON-RPC──► xdpos-beacon :5052 ──beacon API──► dora :8090 (web UI)
```

`xdpos-beacon` reads blocks, masternodes, stakes and QC signers from the node and presents them
as a beacon chain: an XDPoS round is a slot (a timed-out round shows as a missed slot), the round
leader is the proposer, QC signers are the attestations, and the XDPoS commit is finality. dora
itself is unmodified. Mapping details and limits: `xdpos/README.md` in XDCIndia/dora.

## Run it

```bash
./explorer.sh install            # downloads dora-explorer + xdpos-beacon for your OS/arch
./explorer.sh start --rpc http://127.0.0.1:38101,http://127.0.0.1:38102 \
                    --genesis ../devnets/20200/genesis.json \
                    --names ../devnets/20200/validator-names.yaml
open http://127.0.0.1:8090
```

| Command | |
|---|---|
| `install [--from-source]` | Release binaries from XDCIndia/dora, or build the `xdpos-pq-devnet` branch (needs Go ≥ 1.25, npm, several GB of build cache) |
| `start --rpc URLS [--genesis F] [--names F] [--name S] [--port 8090] [--host 127.0.0.1] [--replay-from N]` | Start both processes in the background. Several RPC URLs = failover |
| `status`, `logs`, `stop`, `restart …` | |

Requirements on the node: the `XDPoS` RPC API enabled (`--http-api …,XDPoS`; every script here
already does it). `admin` is optional (peer list). The explorer only needs read access.

`--replay-from N` shows block N as the head and advances at 1 block/s: use it to browse a stopped
devnet from its data.

## Notes

- Disk: dora's sqlite grows with the chain. `start` refuses to run below 2 GB free
  (`MIN_FREE_MB`), because a full disk halts the devnet itself.
- The UI listens on 127.0.0.1 by default. To share it, put only port 8090 behind a tunnel
  (Tailscale Funnel, Cloudflare Tunnel). Do not expose node RPC ports publicly.
- Restart the explorer after a long chain stall: the adapter aligns dora's clock to the chain
  head at start-up.
- The first XDPoS V2 epoch (rounds 1–899) can show ~20 % proposer mismatches; later epochs match.
