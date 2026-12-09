#!/usr/bin/env python3
"""pqtx: post-quantum accounts and transactions for XDC PQ devnets.

Independent implementation (dilithium-py, no client code) of:
  - PQ address   = keccak256("XDC-PQ-ADDRESS" || mldsa44_pk)[12:]
  - PQ tx (0x50) = 0x50 || rlp([chainId, nonce, gasPrice, gas, to, value, data, accessList, pubKey, signature])
  - signature    = ML-DSA-44 (FIPS 204, pure, deterministic) over
                   keccak256(0x50 || rlp([chainId, nonce, gasPrice, gas, to, value, data, accessList, pubKey]))
                   with context "XDC-PQ-TX"
  - precompiles  = 0x0120 ML-DSA-44, 0x0113 ML-DSA-65, 0x0115 SLH-DSA-SHA2-128s: input pk||sig||msg, empty context

usage:
  pqtx.py new KEYFILE                         create a PQ account (ML-DSA-44 seed in KEYFILE, mode 600)
  pqtx.py address KEYFILE                     print its PQ address
  pqtx.py balance --rpc URL ADDRESS
  pqtx.py send --rpc URL --key KEYFILE --to ADDR --value XDC [--data HEX] [--gas N]
  pqtx.py verify --rpc URL                    call the 0x0120 precompile with a valid and tampered signatures
"""
import argparse, json, os, secrets, sys, time, urllib.request
from Crypto.Hash import keccak
from dilithium_py.ml_dsa import ML_DSA_44

PQ_TX_TYPE = 0x50
TX_CTX = b"XDC-PQ-TX"
ADDR_DOMAIN = b"XDC-PQ-ADDRESS"
PQ_INTRINSIC = 72000


def k256(*parts):
    h = keccak.new(digest_bits=256)
    for p in parts:
        h.update(p)
    return h.digest()


def _prefix(n, short, long_):
    if n < 56:
        return bytes([short + n])
    L = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([long_ + len(L)]) + L


def rlp(x):
    if isinstance(x, list):
        body = b"".join(rlp(e) for e in x)
        return _prefix(len(body), 0xc0, 0xf7) + body
    if isinstance(x, int):
        x = x.to_bytes((x.bit_length() + 7) // 8, "big") if x else b""
    if len(x) == 1 and x[0] < 0x80:
        return x
    return _prefix(len(x), 0x80, 0xb7) + x


def rpc(url, method, params):
    req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 {"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=20))
    if "error" in r:
        raise SystemExit(f"pqtx: {method}: {r['error'].get('message', r['error'])}")
    return r["result"]


def load_key(path):
    seed = bytes.fromhex(open(path).read().strip())
    pk, sk = ML_DSA_44.key_derive(seed)
    return pk, sk


def pq_address(pk):
    return "0x" + k256(ADDR_DOMAIN, pk)[12:].hex()


def build_tx(chain_id, nonce, gas_price, gas, to, value, data, pk, sk):
    to_b = bytes.fromhex(to[2:]) if to else b""
    payload = [chain_id, nonce, gas_price, gas, to_b, value, data, [], pk]
    sighash = k256(bytes([PQ_TX_TYPE]), rlp(payload))
    sig = ML_DSA_44.sign(sk, sighash, ctx=TX_CTX, deterministic=True)
    return bytes([PQ_TX_TYPE]) + rlp(payload + [sig]), sighash, sig


def cmd_new(a):
    if os.path.exists(a.keyfile):
        sys.exit(f"pqtx: {a.keyfile} exists")
    fd = os.open(a.keyfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.write(fd, secrets.token_bytes(32).hex().encode() + b"\n"); os.close(fd)
    pk, _ = load_key(a.keyfile)
    print(pq_address(pk))


def cmd_address(a):
    print(pq_address(load_key(a.keyfile)[0]))


def cmd_balance(a):
    print(int(rpc(a.rpc, "eth_getBalance", [a.address, "latest"]), 16) / 1e18, "XDC")


def cmd_send(a):
    pk, sk = load_key(a.key)
    frm = pq_address(pk)
    chain_id = int(rpc(a.rpc, "eth_chainId", []), 16)
    nonce = int(rpc(a.rpc, "eth_getTransactionCount", [frm, "pending"]), 16)
    gas_price = int(rpc(a.rpc, "eth_gasPrice", []), 16)
    data = bytes.fromhex(a.data[2:] if a.data.startswith("0x") else a.data) if a.data else b""
    value = int(float(a.value) * 10**18) if a.value else 0
    gas = a.gas or (21000 + PQ_INTRINSIC + 16 * len(data) + (40000 if data else 0))
    raw, sighash, sig = build_tx(chain_id, nonce, gas_price, gas, a.to, value, data, pk, sk)
    h = rpc(a.rpc, "eth_sendRawTransaction", ["0x" + raw.hex()])
    print(f"from {frm}  nonce {nonce}  tx {h}  ({len(raw)} bytes, ML-DSA-44 signature {len(sig)} B)")
    for _ in range(90):
        rc = rpc(a.rpc, "eth_getTransactionReceipt", [h])
        if rc:
            print(f"mined in block {int(rc['blockNumber'], 16)}  status {rc['status']}  gasUsed {int(rc['gasUsed'], 16)}  type {rc.get('type')}")
            return 0 if rc["status"] == "0x1" else 1
        time.sleep(1)
    sys.exit("pqtx: no receipt after 90 s")


def cmd_verify(a):
    seed = bytes(range(32))
    pk, sk = ML_DSA_44.key_derive(seed)
    msg = b"verify me through the 0x0120 precompile"
    sig = ML_DSA_44.sign(sk, msg, deterministic=True)  # empty context, like the precompile
    flip = lambda b, i: b[:i] + bytes([b[i] ^ 1]) + b[i + 1:]
    cases = {"valid": pk + sig + msg, "signature bit": pk + flip(sig, 10) + msg, "message bit": pk + sig + flip(msg, 0),
             "public key bit": flip(pk, 0) + sig + msg, "truncated": (pk + sig)[:-1]}
    for name, inp in cases.items():
        out = rpc(a.rpc, "eth_call", [{"to": "0x0000000000000000000000000000000000000120", "data": "0x" + inp.hex()}, "latest"])
        print(f"  0x0120 {name:15s} -> {int(out, 16) if out != '0x' else 'empty'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("new"); p.add_argument("keyfile"); p.set_defaults(f=cmd_new)
    p = sp.add_parser("address"); p.add_argument("keyfile"); p.set_defaults(f=cmd_address)
    p = sp.add_parser("balance"); p.add_argument("--rpc", required=True); p.add_argument("address"); p.set_defaults(f=cmd_balance)
    p = sp.add_parser("send"); p.add_argument("--rpc", required=True); p.add_argument("--key", required=True)
    p.add_argument("--to"); p.add_argument("--value", default="0"); p.add_argument("--data", default=""); p.add_argument("--gas", type=int)
    p.set_defaults(f=cmd_send)
    p = sp.add_parser("verify"); p.add_argument("--rpc", required=True); p.set_defaults(f=cmd_verify)
    a = ap.parse_args()
    sys.exit(a.f(a) or 0)


if __name__ == "__main__":
    main()
