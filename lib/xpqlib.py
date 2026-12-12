#!/usr/bin/env python3
"""Helpers for ./xpq (stdlib only): JSON-RPC, enodes, genesis facts, staking."""
import json
import re
import sys
import time
import urllib.request

VALIDATOR = "0x0000000000000000000000000000000000000088"
REGISTRY = "0x0000000000000000000000000000000000005051"


def rpc(url, method, params=None, timeout=10):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []}).encode()
    req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=timeout))
    if "error" in r:
        raise RuntimeError(f"{method}: {r['error'].get('message', r['error'])}")
    return r["result"]


def norm(a):
    a = a.strip()
    return "0x" + a[3:] if a.lower().startswith("xdc") else a


def die(msg):
    print(f"xpq: {msg}", file=sys.stderr)
    sys.exit(1)


# ---- small queries -------------------------------------------------------

def cmd_height(url):
    print(int(rpc(url, "eth_blockNumber", timeout=3), 16))


def cmd_enode(url, host="127.0.0.1"):
    e = rpc(url, "admin_nodeInfo", timeout=3)["enode"].split("?")[0]
    if host != "keep":
        # oldxdc reports [::] as host: replace everything between @ and the last :port
        e = re.sub(r"@.*:(\d+)$", rf"@{host}:\1", e)
    print(e)


def cmd_addpeer(url, enode):
    rpc(url, "admin_addPeer", [enode], timeout=5)


def cmd_genesis(path, field):
    g = json.load(open(path))
    if field == "chainid":
        print(g["config"]["chainId"])
    elif field == "signers":
        e = g["extraData"][66:-130]
        print(",".join("0x" + e[i:i + 40] for i in range(0, len(e), 40)))
    elif field == "pqfork":
        print(g["config"].get("XDPoS", {}).get("pqConsensusBlock", 0))
    else:
        die(f"unknown genesis field {field}")


# ---- keys (secp256k1, stdlib only) ------------------------------------------
_P = 2 ** 256 - 2 ** 32 - 977
_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
_G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
      0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)


def _add(a, b):
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0] and (a[1] + b[1]) % _P == 0:
        return None
    if a == b:
        m = 3 * a[0] * a[0] * pow(2 * a[1], -1, _P)
    else:
        m = (b[1] - a[1]) * pow(b[0] - a[0], -1, _P)
    x = (m * m - a[0] - b[0]) % _P
    return x, (m * (a[0] - x) - a[1]) % _P


def _mul(k, pt=_G):
    r = None
    while k:
        if k & 1:
            r = _add(r, pt)
        pt = _add(pt, pt)
        k >>= 1
    return r


def key_address(priv_hex):
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from keccak import keccak256
    x, y = _mul(int(priv_hex, 16))
    return "0x" + keccak256(x.to_bytes(32, "big") + y.to_bytes(32, "big"))[12:].hex()


def cmd_keygen(path):
    """New random ECDSA key: writes the hex private key (mode 600), prints the address."""
    import os
    while True:
        k = int.from_bytes(os.urandom(32), "big")
        if 0 < k < _N:
            break
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(hex(k)[2:].rjust(64, "0") + "\n")
    print(key_address(hex(k)))


def cmd_keyaddr(path):
    print(key_address(open(path).read().strip()))


# ---- genesis generation ----------------------------------------------------
# XDCValidator (0x88) storage as puppeth writes it, mapped slot by slot from
# networks/template/genesis.json (cmd_mkgenesis reproduces that file exactly):
#   1 validatorsState[cand] = {owner|isCandidate<<160, cap, voters[owner] = stake}
#   2 voters[cand] = [owner]        6 ownerToCandidate[owner] = [cands]
#   7 owners = [owner]              8 candidates = [cands]
#   9 candidateCount  10 ownerCount  11..15 caps/limits (kept from the template)
CAND_CAP = 50_000 * 10 ** 18      # validatorsState[cand].cap as puppeth sets it
OWNER_STAKE = 10_000_000 * 10 ** 18


def _w(n):
    return "0x" + hex(n)[2:].rjust(64, "0")


def _slot(n):
    return n.to_bytes(32, "big")


def _maploc(addr, slot):
    from keccak import keccak256
    return int.from_bytes(keccak256(bytes.fromhex(addr.rjust(64, "0")) + _slot(slot)), "big")


def _arrloc(slot_int):
    from keccak import keccak256
    return int.from_bytes(keccak256(_slot(slot_int)), "big")


def validator_storage(template_storage, owner, cands):
    st = {k: v for k, v in template_storage.items() if int(k, 16) in range(11, 16)}
    o = int(owner, 16)

    def put(k, v):
        st[_w(k)] = _w(v)

    put(7, 1); put(8, len(cands)); put(9, len(cands)); put(10, 1)
    put(_arrloc(7), o)
    put(_maploc(owner, 6), len(cands))
    own = _arrloc(_maploc(owner, 6))
    for i, c in enumerate(cands):
        put(_arrloc(8) + i, int(c, 16))
        put(own + i, int(c, 16))
        base = _maploc(c, 1)
        put(base, (1 << 160) | o)
        put(base + 1, CAND_CAP)
        put(_maploc(owner, base + 2), OWNER_STAKE)
        put(_maploc(c, 2), 1)
        put(_arrloc(_maploc(c, 2)), o)
    return st


def cmd_mkgenesis(template, out, chain_id, owner, signers, scheme="mldsa", timestamp=""):
    """Genesis for any chain id and any set of signers (sorted), owned by `owner`.
    scheme ecdsa drops the PQ fork; the PQ schemes keep the template's fork ladder."""
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    g = json.load(open(template))
    owner = norm(owner).lower()[2:]
    cands = sorted(norm(s).lower()[2:] for s in signers.split(","))
    if owner not in cands:
        die("the owner must be one of the signers")
    if not 1 <= len(cands) <= 18:
        die("1..18 genesis masternodes (XDCValidator maxValidatorNumber is 18)")
    old_e = g["extraData"][66:-130]
    old = {old_e[i:i + 40] for i in range(0, len(old_e), 40)}
    rich = next(v["balance"] for a, v in g["alloc"].items() if a.lower().removeprefix("0x") in old)
    alloc = {a: v for a, v in g["alloc"].items() if a.lower().removeprefix("0x") not in old}
    for c in cands:
        alloc[c] = {"balance": rich}
    v = alloc["0000000000000000000000000000000000000088"]
    v["storage"] = validator_storage(v["storage"], owner, cands)
    v["balance"] = hex(CAND_CAP * len(cands))
    g["alloc"] = alloc
    g["extraData"] = "0x" + "00" * 32 + "".join(cands) + "00" * 65
    g["config"]["chainId"] = int(chain_id)
    g["config"]["XDPoS"]["foudationWalletAddr"] = "0x" + owner
    if scheme == "ecdsa":
        g["config"]["XDPoS"].pop("pqConsensusBlock", None)
        g["config"]["XDPoS"].pop("pqTxBlock", None)
    g["timestamp"] = timestamp or hex(int(time.time()))
    json.dump(g, open(out, "w"), indent=1)
    print(f"genesis: chain {chain_id}, {len(cands)} masternodes, owner 0x{owner}, scheme {scheme}")


def cmd_reachable(enodes, timeout="5"):
    """Print how many of the comma-separated enode://...@host:port answer a TCP connect."""
    import socket
    n = 0
    for e in filter(None, enodes.split(",")):
        m = re.match(r"enode://[0-9a-fA-F]+@\[?([^\]]+?)\]?:(\d+)", e.strip())
        if not m:
            continue
        try:
            socket.create_connection((m.group(1), int(m.group(2))), timeout=float(timeout)).close()
            n += 1
        except OSError:
            pass
    print(n)


def cmd_portsbusy(*ports):
    """Print the ports among `ports` that something already listens on (TCP)."""
    import socket
    busy = []
    for p in ports:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # like the clients themselves: a port held only by closed (TIME_WAIT) sockets is free
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", int(p)))
        except OSError:
            busy.append(p)
        finally:
            s.close()
    if busy:
        print(" ".join(busy))


def cmd_wait_rpc(url, secs):
    end = time.time() + float(secs)
    while time.time() < end:
        try:
            rpc(url, "eth_blockNumber", timeout=2)
            return
        except Exception:
            time.sleep(1)
    die(f"{url} did not answer within {secs}s")


def cmd_status(*nodes):
    """nodes: name|client|role|rpc ..."""
    rows, ref = [], {}
    for spec in nodes:
        name, client, role, url = spec.split("|")
        try:
            b = rpc(url, "eth_getBlockByNumber", ["latest", False], timeout=3)
            h = int(b["number"], 16)
            peers = int(rpc(url, "net_peerCount", timeout=3), 16)
            qc = (len(b["extraData"]) - 2) // 2
            ref.setdefault(h, b["hash"])
            rows.append((name, client, role, str(h), str(peers), b["hash"][:10], "PQ" if qc > 2000 else ("ECDSA" if qc > 97 else "V1"), url))
        except Exception:
            rows.append((name, client, role, "down", "-", "-", "-", url))
    fmt = "{:<8} {:<7} {:<11} {:>8} {:>5}  {:<10} {:<6}  {}"
    print(fmt.format("node", "client", "role", "height", "peers", "head", "QC", "rpc"))
    for r in rows:
        print(fmt.format(*r))
    import os
    if os.environ.get("XPQ_SCHEME") == "ecdsa":
        return
    try:
        reg = (len(rpc(rows[0][7], "eth_getCode", [REGISTRY, "latest"], timeout=3)) - 2) // 2
        mn = rpc(rows[0][7], "XDPoS_getMasternodesByNumber", ["latest"], timeout=3)
        n = len(mn.get("Masternodes") or [])
        print(f"PQ key registry: {'deployed' if reg else 'not deployed yet'}"
              + (f"   masternodes: {n}" if n else "   (consensus V1 until block 2700)"))
    except Exception:
        pass


# ---- transactions (sent from an unlocked account on the given RPC) --------

def send(url, frm, label, to, data, value=0, gas=1_000_000, attempts=4):
    """Send from an unlocked account and wait for the receipt. A masternode's own
    automatic block-signing txs can take the same nonce and push ours out of the
    pool, so a tx that vanishes is re-sent with a fresh nonce."""
    for attempt in range(1, attempts + 1):
        nonce = rpc(url, "eth_getTransactionCount", [frm, "pending"])
        tx = {"from": frm, "to": to, "data": data, "gas": hex(gas),
              "gasPrice": rpc(url, "eth_gasPrice"), "nonce": nonce}
        if value:
            tx["value"] = hex(value)
        try:
            h = rpc(url, "eth_sendTransaction", [tx])
        except RuntimeError as e:
            print(f"  {label}: send failed ({e}), attempt {attempt}/{attempts}")
            time.sleep(3)
            continue
        for _ in range(60):
            rc = rpc(url, "eth_getTransactionReceipt", [h])
            if rc:
                ok = rc["status"] == "0x1"
                print(f"  {label}: block {int(rc['blockNumber'], 16)} {'ok' if ok else 'REVERTED'}")
                if not ok:
                    raise RuntimeError(f"{label} reverted")
                return
            if rpc(url, "eth_getTransactionByHash", [h]) is None:
                break  # dropped from the pool: resend
            time.sleep(1)
        print(f"  {label}: no receipt, re-sending (attempt {attempt}/{attempts})")
    raise RuntimeError(f"{label}: not mined after {attempts} attempts")


def funder(url, frm):
    return norm(frm) if frm else norm(rpc(url, "eth_coinbase"))


def cmd_wait_registry(url, min_height="1810"):
    """Registry is injected at PQfork-2*epoch and usable from Constantinople."""
    shown = False
    while True:
        try:
            h = int(rpc(url, "eth_blockNumber", timeout=3), 16)
            code = rpc(url, "eth_getCode", [REGISTRY, "latest"], timeout=3)
            if len(code) > 2 and h >= int(min_height):
                return
            if not shown:
                print(f"  waiting for the PQ key registry (block {h}; usable from ~{min_height}) ...", flush=True)
                shown = True
        except Exception:
            pass
        time.sleep(5)


def reg_gas():
    # an SLH-DSA proof of possession costs ~5.5M gas to verify
    import os
    return 8_000_000 if os.environ.get("XPQ_SCHEME") == "slhdsa" else 4_000_000


def cmd_register(url, regdata, frm=""):
    """Register a PQ key. The sender must be the candidate itself or its owner."""
    send(url, funder(url, frm), "PQ key register", REGISTRY, regdata, gas=reg_gas())


def cmd_stake(url, candidate, regdata, frm=""):
    """KYC + propose (minCandidateCap) + PQ key registration, paid by `frm`."""
    owner = funder(url, frm)
    cand = norm(candidate).lower()
    cap = int(rpc(url, "eth_call", [{"to": VALIDATOR, "data": "0xd55b7dff"}, "latest"]), 16)
    bal = int(rpc(url, "eth_getBalance", [owner, "latest"]), 16)
    print(f"  funder {owner}: {bal / 1e18:,.0f} XDC, stake needed {cap / 1e18:,.0f} XDC")
    if bal < cap + 10 ** 18:
        die("funder balance too low for the stake")

    def is_cand():
        return int(rpc(url, "eth_call", [{"to": VALIDATOR, "data": "0xd51b9e93" + cand[2:].rjust(64, "0")}, "latest"]), 16) == 1

    if is_cand():
        print("  already a candidate")
    else:
        kyc = f"xpq-{cand[2:10]}".encode()
        data = "0xf5c95125" + hex(32)[2:].rjust(64, "0") + hex(len(kyc))[2:].rjust(64, "0") + kyc.hex().ljust(64, "0")
        send(url, owner, "uploadKYC", VALIDATOR, data)
        send(url, owner, "propose", VALIDATOR, "0x01267951" + cand[2:].rjust(64, "0"), value=cap)
    if regdata and regdata != "-":  # "-" = ECDSA network, no PQ key to register
        send(url, owner, "PQ key register", REGISTRY, regdata, gas=reg_gas())


def cmd_fund(url, frm, to, wei_hex):
    """Plain value transfer from an unlocked ECDSA account (funding a PQ account)."""
    send(url, norm(frm), f"fund {to}", to, "0x", value=int(wei_hex, 16), gas=21000)
    print(f"  balance of {to}: {int(rpc(url, 'eth_getBalance', [to, 'latest']), 16) / 1e18} XDC")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        die("usage: xpqlib.py <command> args...")
    fn = globals().get("cmd_" + sys.argv[1].replace("-", "_"))
    if not fn:
        die(f"unknown command {sys.argv[1]}")
    try:
        fn(*sys.argv[2:])
    except RuntimeError as e:
        die(str(e))
