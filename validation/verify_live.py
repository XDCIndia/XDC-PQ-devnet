"""verify_live: independent check of live PQ consensus signatures on an XDPoS 2.0
PQ devnet. Uses no client code: own RLP + keccak (pycryptodome), dilithium-py for
ML-DSA-44, and read-only JSON-RPC (blocks, eth_call on the key registry,
XDPoS_getMasternodesByNumber). Prints a JSON report.

usage: verify_live.py --rpc URL [--rpc URL ...] [--from N] [--to N] [--max 300]
The first --rpc is the reference node; every block is also compared across all.
"""
import argparse, json, math, random, urllib.request
from Crypto.Hash import keccak
from dilithium_py.ml_dsa import ML_DSA_44 as D

REGISTRY = "0x0000000000000000000000000000000000005051"


def k256(*parts):
    h = keccak.new(digest_bits=256)
    for p in parts:
        h.update(p)
    return h.digest()


def rpc(url, method, params):
    req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 {"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=15))
    if "error" in r:
        raise RuntimeError(f"{method}: {r['error']}")
    return r["result"]


# ---- RLP -------------------------------------------------------------------
def rlp_dec(b, i=0):
    x = b[i]
    if x < 0x80:
        return b[i:i + 1], i + 1
    if x < 0xb8:
        n = x - 0x80; return b[i + 1:i + 1 + n], i + 1 + n
    if x < 0xc0:
        ll = x - 0xb7; n = int.from_bytes(b[i + 1:i + 1 + ll], "big"); s = i + 1 + ll; return b[s:s + n], s + n
    if x < 0xf8:
        n = x - 0xc0; s = i + 1
    else:
        ll = x - 0xf7; n = int.from_bytes(b[i + 1:i + 1 + ll], "big"); s = i + 1 + ll
    out, j = [], s
    while j < s + n:
        v, j = rlp_dec(b, j); out.append(v)
    return out, s + n


def _prefix(n, short, long_):
    if n < 56:
        return bytes([short + n])
    L = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([long_ + len(L)]) + L


def rlp_enc(x):
    if isinstance(x, list):
        body = b"".join(rlp_enc(e) for e in x)
        return _prefix(len(body), 0xc0, 0xf7) + body
    if isinstance(x, int):
        x = x.to_bytes((x.bit_length() + 7) // 8, "big") if x else b""
    if len(x) == 1 and x[0] < 0x80:
        return x
    return _prefix(len(x), 0x80, 0xb7) + x


def u(b): return int.from_bytes(b, "big") if b else 0
def hx(s): return bytes.fromhex(s[2:] if s.startswith("0x") else s)


# ---- chain reads -----------------------------------------------------------
def header_hash_from_rpc(b):
    """Recompute the XDC header hash from RPC fields (XDPoSChain Header field order)."""
    f = [hx(b["parentHash"]), hx(b["sha3Uncles"]), hx(b["miner"]), hx(b["stateRoot"]), hx(b["transactionsRoot"]),
         hx(b["receiptsRoot"]), hx(b["logsBloom"]), int(b["difficulty"], 16), int(b["number"], 16),
         int(b["gasLimit"], 16), int(b["gasUsed"], 16), int(b["timestamp"], 16), hx(b["extraData"]),
         hx(b["mixHash"]), hx(b["nonce"]), hx(b.get("validators") or "0x"), hx(b.get("validator") or "0x"),
         hx(b.get("penalties") or "0x")]
    if b.get("baseFeePerGas") is not None:
        f.append(int(b["baseFeePerGas"], 16))
    return "0x" + k256(rlp_enc(f)).hex()


def abi_bytes(ret):
    r = hx(ret)
    if len(r) < 64:
        return b""
    off = u(r[:32]); n = u(r[off:off + 32]); return r[off + 32:off + 32 + n]


def sel(sig): return "0x" + k256(sig.encode()).hex()[:8]


SEL_KEY, SEL_POP = sel("pqKey(address)"), sel("pqPoP(address)")
_keys = {}


def reg_key(url, addr, block):
    k = (addr, block)
    if k not in _keys:
        a = addr[2:].lower().rjust(64, "0")
        pk = abi_bytes(rpc(url, "eth_call", [{"to": REGISTRY, "data": SEL_KEY + a}, hex(block)]))
        pop = abi_bytes(rpc(url, "eth_call", [{"to": REGISTRY, "data": SEL_POP + a}, hex(block)]))
        _keys[k] = (pk, pop)
    return _keys[k]


def vote_hash(bi_hash, bi_round, bi_number, gap):
    return k256(rlp_enc([[bi_hash, bi_round, bi_number], gap]))


def ctx(kind, chain_id): return f"XDPoS2-{kind}:{chain_id}".encode()


def verify(pk, msg, sig, c):
    try:
        return bool(D.verify(pk, msg, sig, c))
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rpc", action="append", required=True)
    ap.add_argument("--from", dest="frm", type=int, default=0)
    ap.add_argument("--to", type=int, default=0)
    ap.add_argument("--max", type=int, default=300)
    ap.add_argument("--neg", type=int, default=30, help="real votes to tamper per negative test")
    a = ap.parse_args()
    ref = a.rpc[0]
    chain_id = int(rpc(ref, "eth_chainId", []), 16)
    head = int(rpc(ref, "eth_blockNumber", []), 16)
    to = a.to or head - 1
    thr = 0.667
    blocks = list(range(max(a.frm, 1), to + 1))
    if len(blocks) > a.max:
        step = len(blocks) / a.max
        blocks = sorted({blocks[int(i * step)] for i in range(a.max)} | {blocks[-1]})

    R = {k: [0, 0] for k in ["header hash recomputed from RPC fields", "certified block hash matches chain",
                             "bitmap well formed and >= threshold", "signature count == bitmap popcount",
                             "registered key has valid PoP", "ML-DSA-44 vote signature valid (independent)",
                             "QC fully valid", "same block hash on every client"]}
    kinds = {"ML-DSA": 0, "ECDSA": 0, "V1": 0}
    first_pq = None; gaps = set(); epochs_n = set(); real = []
    def mark(k, ok): R[k][0 if ok else 1] += 1

    for n in blocks:
        b = rpc(ref, "eth_getBlockByNumber", [hex(n), False])
        mark("header hash recomputed from RPC fields", header_hash_from_rpc(b) == b["hash"])
        hashes = set()
        for url in a.rpc:
            try:
                hashes.add(rpc(url, "eth_getBlockByNumber", [hex(n), False])["hash"])
            except Exception:
                hashes.add("unavailable@" + url)
        mark("same block hash on every client", len(hashes) == 1)
        e = hx(b["extraData"])
        try:  # V2: version byte >= 2, then rlp [round, QC]; V1: vanity + seal
            dec, end = rlp_dec(e, 1)
            assert e[0] >= 2 and end == len(e) and isinstance(dec, list) and len(dec) == 2 and isinstance(dec[1], list)
            rnd, qc = dec
        except Exception:
            kinds["V1"] += 1; continue
        bi, sigs, gap = qc[0], qc[1], u(qc[2])
        signers = qc[3] if len(qc) > 3 else b""
        if not signers:
            kinds["ECDSA"] += 1; continue
        kinds["ML-DSA"] += 1; first_pq = first_pq or n; gaps.add(gap)
        bh, br, bn = bi[0], u(bi[1]), u(bi[2])
        cert = rpc(ref, "eth_getBlockByNumber", [hex(bn), False])
        mark("certified block hash matches chain", cert["hash"] == "0x" + bh.hex())
        mn = rpc(ref, "XDPoS_getMasternodesByNumber", [hex(bn)])["Masternodes"]
        epochs_n.add(len(mn))
        N = len(mn); need = math.ceil(N * thr - 1e-9)
        idx = [i for i in range(len(signers) * 8) if signers[i // 8] >> (i % 8) & 1]
        mark("bitmap well formed and >= threshold", len(signers) == (N + 7) // 8 and all(i < N for i in idx) and len(idx) >= need)
        mark("signature count == bitmap popcount", len(sigs) == len(idx))
        msg = vote_hash(bh, br, bn, gap)
        ok_all = True
        for i, sig in zip(idx, sigs):
            addr = mn[i]
            pk, pop = reg_key(ref, addr, gap)
            popok = verify(pk, k256(b"XDPoS2-PQ-POP", hx(addr), pk), pop, b"XDPoS2-POP")
            mark("registered key has valid PoP", popok)
            ok = verify(pk, msg, sig, ctx("VOTE", chain_id))
            mark("ML-DSA-44 vote signature valid (independent)", ok)
            ok_all &= ok and popok
            real.append((pk, msg, sig, addr, gap, [mn[j] for j in idx if j != i]))
        mark("QC fully valid", ok_all and len(sigs) == len(idx) and len(idx) >= need)

    # negative tests on real votes
    random.seed(1)
    sample = random.sample(real, min(a.neg, len(real))) if real else []
    def flip(b, bit=None):
        b = bytearray(b); i = random.randrange(len(b) * 8) if bit is None else bit; b[i // 8] ^= 1 << (i % 8); return bytes(b)
    neg = {"flip one bit of the signature": 0, "flip one bit of the signed message": 0,
           "vote signature checked as a timeout (context kind)": 0, "wrong chain id in the context": 0,
           "verify with another masternode's key": 0, "truncated signature": 0}
    tried = {k: 0 for k in neg}
    for pk, msg, sig, addr, gap, others in sample:
        tests = {"flip one bit of the signature": (pk, msg, flip(sig), ctx("VOTE", chain_id)),
                 "flip one bit of the signed message": (pk, flip(msg), sig, ctx("VOTE", chain_id)),
                 "vote signature checked as a timeout (context kind)": (pk, msg, sig, ctx("TIMEOUT", chain_id)),
                 "wrong chain id in the context": (pk, msg, sig, ctx("VOTE", chain_id + 1)),
                 "truncated signature": (pk, msg, sig[:-1], ctx("VOTE", chain_id))}
        if others:
            opk, _ = reg_key(ref, others[0], gap)
            tests["verify with another masternode's key"] = (opk, msg, sig, ctx("VOTE", chain_id))
        for k, (p, m, s, c) in tests.items():
            tried[k] += 1
            if not verify(p, m, s, c):
                neg[k] += 1

    print(json.dumps({
        "chainId": chain_id, "head": head, "blocks_checked": len(blocks), "range": [blocks[0], blocks[-1]],
        "qc_kinds": kinds, "first_pq_qc_block": first_pq, "pq_key_epochs_gap_blocks": sorted(gaps),
        "committee_sizes": sorted(epochs_n), "clients": a.rpc,
        "checks": {k: {"pass": v[0], "fail": v[1]} for k, v in R.items()},
        "negative_tests_rejected": {k: f"{neg[k]}/{tried[k]}" for k in neg},
        "verifier": "dilithium-py ML-DSA-44 + pycryptodome keccak, no client code",
    }, indent=1))


if __name__ == "__main__":
    main()
