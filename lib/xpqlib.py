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
            rows.append((name, client, role, str(h), str(peers), b["hash"][:10], "ML-DSA" if qc > 2000 else ("ECDSA" if qc > 97 else "V1"), url))
        except Exception:
            rows.append((name, client, role, "down", "-", "-", "-", url))
    fmt = "{:<8} {:<7} {:<11} {:>8} {:>5}  {:<10} {:<6}  {}"
    print(fmt.format("node", "client", "role", "height", "peers", "head", "QC", "rpc"))
    for r in rows:
        print(fmt.format(*r))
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


def cmd_register(url, regdata, frm=""):
    """Register a PQ key. The sender must be the candidate itself or its owner."""
    send(url, funder(url, frm), "PQ key register", REGISTRY, regdata, gas=4_000_000)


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
    send(url, owner, "PQ key register", REGISTRY, regdata, gas=4_000_000)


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
