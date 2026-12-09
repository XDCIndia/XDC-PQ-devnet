"""acvp_py: NIST ACVP ML-DSA-44 vectors through dilithium-py, an independent
pure-Python FIPS 204 implementation (shares no code with circl or fips204).
Used as the third, independent verifier."""
import json, sys
from collections import defaultdict
from dilithium_py.ml_dsa import ML_DSA_44 as D
import dilithium_py

d = sys.argv[1]
load = lambda n: json.load(open(f"{d}/{n}.json"))
res = defaultdict(lambda: {"Pass": 0, "Fail": 0, "NA": 0}); fails = []
def mark(k, ok, i):
    res[k]["Pass" if ok else "Fail"] += 1
    if not ok: fails.append(f"{k}#{i}")
H = bytes.fromhex
def mprime(ctx, m): return bytes([0, len(ctx)]) + ctx + m   # FIPS 204 Alg. 2/3, pure

for g in load("ML-DSA-keyGen-FIPS204")["testGroups"]:
    if g["parameterSet"] != "ML-DSA-44": continue
    for c in g["tests"]:
        pk, sk = D.key_derive(H(c["seed"]))
        mark("keyGen", pk == H(c["pk"]) and sk == H(c["sk"]), c["tcId"])
for g in load("ML-DSA-sigGen-FIPS204")["testGroups"]:
    if g["parameterSet"] != "ML-DSA-44": continue
    det = g["deterministic"]; iface = g["signatureInterface"]; ph = g["preHash"]; emu = g["externalMu"]
    for c in g["tests"]:
        i = f'{g["tgId"]}/{c["tcId"]}'; sk = H(c["sk"]); rnd = bytes(32) if det else H(c["rnd"]); want = H(c["signature"])
        if iface == "external" and ph == "pure":
            ctx, m = H(c["context"]), H(c["message"])
            mark("sigGen output verifies (pure)", D.verify(H(c["pk"]), m, want, ctx), i)
            mark("sigGen exact (pure, det+hedged)", D._sign_internal(sk, mprime(ctx, m), rnd) == want, i)
        elif iface == "internal" and not emu:
            mark("sigGen exact (internal)", D._sign_internal(sk, H(c["message"]), rnd) == want, i)
        elif iface == "internal" and emu:
            mark("sigGen exact (external mu)", D._sign_internal(sk, H(c["mu"]), rnd, external_mu=True) == want, i)
        else:
            res["sigGen preHash"]["NA"] += 1
for g in load("ML-DSA-sigVer-FIPS204")["testGroups"]:
    if g["parameterSet"] != "ML-DSA-44": continue
    iface = g["signatureInterface"]; ph = g["preHash"]; emu = g["externalMu"]
    for c in g["tests"]:
        i = f'{g["tgId"]}/{c["tcId"]}'; pk, sig, exp = H(c["pk"]), H(c["signature"]), c["testPassed"]
        def safe(f):
            try: return bool(f())
            except Exception: return False
        if iface == "external" and ph == "pure":
            mark("sigVer (pure)", safe(lambda: D.verify(pk, H(c["message"]), sig, H(c["context"]))) == exp, i)
        elif iface == "internal" and not emu:
            mark("sigVer (internal)", safe(lambda: D._verify_internal(pk, H(c["message"]), sig)) == exp, i)
        else:
            res["sigVer preHash / external mu"]["NA"] += 1
print(json.dumps({"library": "dilithium-py " + getattr(dilithium_py, "__version__", "1.5.1") + " (independent)", "results": res, "failures": fails}))
