"""Which client produced the sampled blocks and signed the votes (net 20200 masternode -> client map)."""
import json, os, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify_live import rpc, hx, rlp_dec, u
CLIENT = {"0x1a7f": "XDPoSChain n1", "0x29cc": "XDPoSChain n2", "0x303e": "XDPoSChain n3", "0x418a": "XDPoSChain n4",
          "0x942d": "legacy XDC n5", "0x8535": "geth n6"}
url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:38201"; lo, hi, step = 4500, 28940, 25
prod, sign = {}, {}
for n in range(lo, hi + 1, step):
    b = rpc(url, "eth_getBlockByNumber", [hex(n), False])
    c = CLIENT.get(b["miner"][:6].lower(), b["miner"][:10]); prod[c] = prod.get(c, 0) + 1
    (rnd, qc), _ = rlp_dec(hx(b["extraData"]), 1)
    if len(qc) < 4 or not qc[3]: continue
    mn = rpc(url, "XDPoS_getMasternodesByNumber", [hex(u(qc[0][2]))])["Masternodes"]
    for i in range(len(qc[3]) * 8):
        if qc[3][i // 8] >> (i % 8) & 1:
            c = CLIENT.get(mn[i][:6].lower(), mn[i][:10]); sign[c] = sign.get(c, 0) + 1
print(json.dumps({"blocks_sampled_every": step, "range": [lo, hi], "produced_by": prod, "vote_signatures_by": sign}, indent=1))
