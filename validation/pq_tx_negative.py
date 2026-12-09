"""pq_tx_negative: send tampered and wrong-chain PQ transactions (type 0x50) to a live node and
check that every one is rejected, while the untampered control is accepted and its replay refused.

usage: pq_tx_negative.py --rpc URL --key FROM.key --to-key TO.key
(keys as created by `xpq pq new`; FROM must be funded)"""
import argparse, json, os, sys, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import pqtx

ap = argparse.ArgumentParser(); ap.add_argument("--rpc", required=True); ap.add_argument("--key", required=True); ap.add_argument("--to-key", required=True)
a = ap.parse_args(); U = a.rpc

def send_raw(raw):
    req = urllib.request.Request(U, json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_sendRawTransaction", "params": ["0x" + raw.hex()]}).encode(), {"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=20))
    return (True, r["result"]) if "result" in r else (False, r["error"]["message"])

pk, sk = pqtx.load_key(a.key); pkB, _ = pqtx.load_key(a.to_key)
frm, to = pqtx.pq_address(pk), pqtx.pq_address(pkB)
chain = int(pqtx.rpc(U, "eth_chainId", []), 16); nonce = int(pqtx.rpc(U, "eth_getTransactionCount", [frm, "pending"]), 16)
gp = int(pqtx.rpc(U, "eth_gasPrice", []), 16); gas, val = 93000, 10**18
good, _, sig = pqtx.build_tx(chain, nonce, gp, gas, to, val, b"", pk, sk)
asm = lambda c, n, t, v, k, s: bytes([0x50]) + pqtx.rlp([c, n, gp, gas, bytes.fromhex(t[2:]), v, b"", [], k, s])
flip = lambda b, i: b[:i] + bytes([b[i] ^ 1]) + b[i + 1:]
cases = {
    "signature bit flipped": asm(chain, nonce, to, val, pk, flip(sig, 77)),
    "recipient changed after signing": asm(chain, nonce, "0x000000000000000000000000000000000000dEaD", val, pk, sig),
    "value changed after signing": asm(chain, nonce, to, val * 100, pk, sig),
    "chain id changed": asm(chain + 1, nonce, to, val, pk, sig),
    "signature cut by one byte": asm(chain, nonce, to, val, pk, sig[:-1]),
    "another key swapped in": asm(chain, nonce, to, val, pkB, sig),
    "validly signed for another chain": pqtx.build_tx(chain + 1, nonce, gp, gas, to, val, b"", pk, sk)[0],
}
fails = 0
for k, raw in cases.items():
    ok, msg = send_raw(raw); fails += ok
    print(f"  {k:34s} -> {'ACCEPTED (BAD)' if ok else 'rejected: ' + msg}")
ok, msg = send_raw(good); fails += not ok
print(f"  {'untampered control':34s} -> {'accepted ' + msg if ok else 'REJECTED (BAD): ' + msg}")
ok, msg = send_raw(good); fails += ok
print(f"  {'replay of the control':34s} -> {'ACCEPTED (BAD)' if ok else 'rejected: ' + msg}")
sys.exit(1 if fails else 0)
