"""Build the XDC PQ devnet validation PDF from the measured result files in ~/pqval."""
import json, os, sys, datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, KeepTogether)

D = os.environ.get("PQVAL_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "out"))
OUT = sys.argv[1]
J = lambda n: json.load(open(f"{D}/{n}.json")) if os.path.exists(f"{D}/{n}.json") else None

for name, f in (("Body", "segoeui.ttf"), ("BodyB", "segoeuib.ttf")):
    for p in (f"/mnt/c/Windows/Fonts/{f}",):
        if os.path.exists(p):
            pdfmetrics.registerFont(TTFont(name, p))
FONT = "Body" if "Body" in pdfmetrics.getRegisteredFontNames() else "Helvetica"
FONTB = "BodyB" if "BodyB" in pdfmetrics.getRegisteredFontNames() else "Helvetica-Bold"
if FONT == "Body" and FONTB == "BodyB":
    from reportlab.pdfbase.pdfmetrics import registerFontFamily
    registerFontFamily("Body", normal="Body", bold="BodyB", italic="Body", boldItalic="BodyB")

ss = getSampleStyleSheet()
NAVY = colors.HexColor("#1f3b5c"); GREEN = colors.HexColor("#1e7b34"); GREY = colors.HexColor("#eef2f6")
H1 = ParagraphStyle("h1", parent=ss["Title"], fontName=FONTB, fontSize=17, leading=21, textColor=NAVY, alignment=0, spaceAfter=4)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName=FONTB, fontSize=12.5, leading=16, textColor=NAVY, spaceBefore=10, spaceAfter=4)
P = ParagraphStyle("p", parent=ss["BodyText"], fontName=FONT, fontSize=9, leading=12.2, spaceAfter=4)
S = ParagraphStyle("s", parent=P, fontSize=8, leading=10.5)
B = ParagraphStyle("b", parent=P, leftIndent=10, bulletIndent=2)
BOX = ParagraphStyle("box", parent=P, backColor=colors.HexColor("#f2f5f9"), borderColor=NAVY, borderWidth=0,
                     borderPadding=(6, 6, 6, 8), leftIndent=4, spaceBefore=4, spaceAfter=8)


def tbl(rows, widths, head=True, green_col=None):
    data = [[Paragraph(str(c), S if i else ParagraphStyle("th", parent=S, fontName=FONTB)) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1 if head else 0)
    st = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9d3de")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("BACKGROUND", (0, 0), (-1, 0), GREY), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    t.setStyle(TableStyle(st))
    return t


def ok(p, f): return f"<font color='#1e7b34'><b>{p} / {p + f}{' pass' if f == 0 else ''}</b></font>" if f == 0 else f"<font color='#b00020'><b>{p} / {p + f}</b></font>"


def acvp_cells(r, key):
    v = r["results"].get(key)
    return ok(v["Pass"], v["Fail"]) if v else "–"


c165, c163, fp, py = J("result-circl-v1.6.5"), J("result-circl-v1.6.3"), J("result-fips204"), J("result-dilithiumpy")
live, who, loc = J("result-live-20200"), J("result-who-20200"), J("result-live-20250")
er = J("result-erigon-20200")

def lib_total(r, keys):
    p = sum(r["results"][k]["Pass"] for k in keys if k in r["results"]); f = sum(r["results"][k]["Fail"] for k in keys if k in r["results"])
    return p, f

GO_KEYS = ["keyGen", "sigGen deterministic exact", "sigGen output verifies", "sigVer"]
RS_KEYS = GO_KEYS + ["sigGen hedged exact (given rnd)"]
PY_KEYS = ["keyGen", "sigGen output verifies (pure)", "sigGen exact (pure, det+hedged)", "sigGen exact (internal)", "sigGen exact (external mu)", "sigVer (pure)", "sigVer (internal)"]
g5, g3, rs, ind = lib_total(c165, GO_KEYS), lib_total(c163, GO_KEYS), lib_total(fp, RS_KEYS), lib_total(py, PY_KEYS)
ch = live["checks"]; neg = live["negative_tests_rejected"]
neg_p = sum(int(v.split("/")[0]) for v in neg.values()); neg_t = sum(int(v.split("/")[1]) for v in neg.values())
today = datetime.datetime.now().strftime("%-d %b %Y")

doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                        title="XDC PQ devnet: NIST FIPS 204 validation", author="XDC PQ devnet team")
def footer(c, d):
    c.saveState(); c.setFont(FONT, 7.5); c.setFillColor(colors.grey)
    c.drawString(16 * mm, 8 * mm, f"XDC PQ devnet validation · chains 20200 / 20250 · {today}")
    c.drawRightString(A4[0] - 16 * mm, 8 * mm, f"Page {d.page}"); c.restoreState()

st = []
st.append(Paragraph("XDC PQ devnet: NIST FIPS 204 validation across all clients", H1))
st.append(Paragraph(f"<b>Date:</b> {today} (IST) &nbsp; <b>Networks:</b> chain 20200 (mixed-client PQ devnet, history to block "
                    f"{live['head']:,}) and chain 20250 (public quickstart network, <font face='Courier'>xpq</font>) &nbsp; "
                    f"<b>Code:</b> github.com/XDCIndia/XDC-PQ-devnet", P))
st.append(Paragraph("Same test families as the xOne devnet report of 8 Dec 2026 (chain 5053): NIST ACVP vectors against every client's "
                    "signature library, an independent check of live consensus signatures, tampering tests, and a PQ Tracker mapping. "
                    "Adapted to this design: pure ML-DSA-44 votes, timeouts and certificates (no ECDSA half), ECDSA block seals, no PQ precompile.", P))

st.append(Paragraph("1. Verdict", H2))
st.append(Paragraph(
    f"<b>Post-quantum consensus voting on a public, multi-client devnet.</b> From the PQ fork every vote, timeout, quorum certificate "
    f"and timeout certificate is signed with FIPS 204 ML-DSA-44 only. An independent verifier with no client code accepted "
    f"<b>{ch['QC fully valid']['pass']} of {ch['QC fully valid']['pass'] + ch['QC fully valid']['fail']}</b> sampled PQ certificates "
    f"and <b>{ch['ML-DSA-44 vote signature valid (independent)']['pass']:,}</b> vote signatures across "
    f"{len(live['pq_key_epochs_gap_blocks'])} key epochs, and rejected <b>{neg_p} of {neg_t}</b> tampered copies. "
    f"Both signature libraries used by our {6} client implementations passed every applicable NIST ACVP case "
    f"(circl {g5[0]}/{sum(g5)} and {g3[0]}/{sum(g3)}, fips204 {rs[0]}/{sum(rs)}), and an independent implementation passed "
    f"{ind[0]}/{sum(ind)}. Block seals, transactions and accounts are still ECDSA.", BOX))
rows = [["Check", "Result", "Scope"],
        ["circl v1.6.5 vs NIST ACVP (XDPoSChain, legacy XDC, geth, xOneGo)", ok(*g5), "ML-DSA-44 keyGen 25, sigGen 45, sigVer 15"],
        ["circl v1.6.3 vs NIST ACVP (erigon)", ok(*g3), "same cases"],
        ["fips204 0.5.0 vs NIST ACVP (xOneRS)", ok(*rs), "+15 hedged signatures reproduced exactly"],
        ["dilithium-py (independent) vs NIST ACVP", ok(*ind), "pure, internal and external-mu interfaces"],
        ["PQ certificates fully verified, independent tool", ok(ch['QC fully valid']['pass'], ch['QC fully valid']['fail']), f"net 20200 blocks {live['range'][0]:,}–{live['range'][1]:,}"],
        ["ML-DSA-44 vote signatures verified", ok(ch['ML-DSA-44 vote signature valid (independent)']['pass'], ch['ML-DSA-44 vote signature valid (independent)']['fail']), f"committees of {' and '.join(map(str, live['committee_sizes']))}"],
        ["Registered keys with a valid proof of possession", ok(ch['registered key has valid PoP']['pass'], ch['registered key has valid PoP']['fail']), "read from the registry at each gap block"],
        ["Identical block on every client", ok(ch['same block hash on every client']['pass'], ch['same block hash on every client']['fail']), "XDPoSChain, legacy XDC, geth"],
        ["Identical block on four clients incl. erigon", ok(er['same'], er['n'] - er['same']) if er else "–", f"blocks {er['range'][0]:,}–{er['range'][1]:,}, {er['pq']} PQ-certified" if er else ""],
        ["Tampered signatures, keys, messages, contexts rejected", ok(neg_p, neg_t - neg_p), "6 kinds of tampering"]]
st.append(tbl(rows, [86, 30, 62]))
st.append(Paragraph("A 6-masternode devnet, not mainnet. Passing ACVP vectors is not a CAVP or CMVP certificate, and nothing here has been audited.", S))

st.append(Paragraph("2. Standards, parameters and clients", H2))
st.append(tbl([["Where", "Standard", "Parameter set", "Mode", "Sizes"],
               ["Votes, timeouts, QCs, TCs", "FIPS 204 (Aug 2024)", "ML-DSA-44 (category 2)", "Pure, deterministic; context <font face='Courier'>XDPoS2-VOTE:&lt;chainId&gt;</font> / <font face='Courier'>XDPoS2-TIMEOUT:&lt;chainId&gt;</font>", "pk 1,312 B · sig 2,420 B"],
               ["Key registration (proof of possession)", "FIPS 204", "ML-DSA-44", "Pure; context <font face='Courier'>XDPoS2-POP</font> over keccak(label ‖ address ‖ pk)", "registry at 0x…5051"],
               ["Certificates", "–", "signer bitmap + one signature per signer", "No aggregation; bitmap order = epoch masternode list", "≈ n × 2,420 B"],
               ["Block seal, transactions", "SEC 2 secp256k1", "ECDSA", "unchanged", "65 B"]], [36, 24, 30, 60, 28]))
st.append(Spacer(1, 4))
st.append(tbl([["Client", "Language", "Role on the PQ devnets", "Signature library"],
               ["XDPoSChain (XinFinOrg) + PQ patch", "Go", "masternode (n1–n4)", "cloudflare/circl v1.6.5"],
               ["Legacy XDC 2.x + PQ port", "Go", "masternode (n5)", "cloudflare/circl v1.6.5"],
               ["XDC geth + PQ port", "Go", "masternode (n6, joined by staking)", "cloudflare/circl v1.6.5"],
               ["XDC erigon + PQ port", "Go", "follower", "cloudflare/circl v1.6.3"],
               ["xOneGo + PQ port", "Go", "follower (Mac mini)", "cloudflare/circl v1.6.5"],
               ["xOneRS + PQ port", "Rust", "follower (Mac mini)", "fips204 0.5.0"],
               ["reth + PQ port", "Rust", "code written, not built", "–"]], [52, 18, 56, 52]))

st.append(Paragraph("3. NIST ACVP vectors (ML-DSA-44)", H2))
st.append(Paragraph("Official files from usnistgov/ACVP-Server gen-val/json-files at commit c719d09ba78c (the same commit as the xOne report). "
                    "SHA-256: keyGen d4f2771f…, sigGen ba88872c…, sigVer 4854f792…. Expected results from NIST's testPassed field; "
                    "every sigGen output must verify; deterministic sigGen must reproduce NIST's signature byte for byte.", P))
st.append(tbl([["Case family (ML-DSA-44)", "circl v1.6.5", "circl v1.6.3", "fips204 0.5.0", "dilithium-py"],
               ["keyGen: seed → pk, sk exact (25)", acvp_cells(c165, "keyGen"), acvp_cells(c163, "keyGen"), acvp_cells(fp, "keyGen"), acvp_cells(py, "keyGen")],
               ["sigGen pure, deterministic: exact (15)", acvp_cells(c165, "sigGen deterministic exact"), acvp_cells(c163, "sigGen deterministic exact"), acvp_cells(fp, "sigGen deterministic exact"), "in next row"],
               ["sigGen pure, hedged: exact with NIST rnd (15)", "API cannot take rnd", "API cannot take rnd", acvp_cells(fp, "sigGen hedged exact (given rnd)"), acvp_cells(py, "sigGen exact (pure, det+hedged)") + " (30)"],
               ["sigGen pure outputs verify (30)", acvp_cells(c165, "sigGen output verifies"), acvp_cells(c163, "sigGen output verifies"), acvp_cells(fp, "sigGen output verifies"), acvp_cells(py, "sigGen output verifies (pure)")],
               ["sigVer pure, with context (15: valid + invalid)", acvp_cells(c165, "sigVer"), acvp_cells(c163, "sigVer"), acvp_cells(fp, "sigVer"), acvp_cells(py, "sigVer (pure)")],
               ["Internal / external-mu sigGen (60), internal sigVer (15)", "n/a (no API)", "n/a (no API)", "n/a (feature off)", acvp_cells(py, "sigGen exact (internal)") + ", " + acvp_cells(py, "sigGen exact (external mu)") + ", " + acvp_cells(py, "sigVer (internal)")],
               ["HashML-DSA (pre-hash) sigGen 30 / sigVer 15", "n/a", "n/a", "n/a (not wired)", "n/a"]], [56, 30, 30, 30, 32]))
st.append(Paragraph("Our consensus uses exactly the pure interface with a non-empty context and deterministic signing, which every library passed in full. "
                    "The other interfaces are not used by the protocol.", S))

st.append(Paragraph("4. Independent check of live consensus signatures (net 20200)", H2))
st.append(Paragraph(f"Read-only replicas of the laptop copy of net 20200 (6 PQ masternodes on three client implementations), history to block {live['head']:,}. "
                    f"{live['blocks_checked']} blocks sampled evenly from {live['range'][0]:,} to {live['range'][1]:,}: {live['qc_kinds']['ML-DSA']} carry ML-DSA certificates "
                    f"(first at block {live['first_pq_qc_block']:,}), {live['qc_kinds']['ECDSA']} the last ECDSA ones before the PQ epoch. For each certificate the tool rebuilds the vote "
                    "hash keccak(rlp([[hash, round, number], gapNumber])), takes the committee from XDPoS_getMasternodesByNumber, reads each signer's key and proof of possession "
                    "from the registry with eth_call at the gap block, checks the bitmap and the 2/3 threshold, and verifies every signature with dilithium-py.", P))
st.append(tbl([["Measure", "Result"]] + [[k[0].upper() + k[1:], ok(v["pass"], v["fail"])] for k, v in ch.items()] +
              [["Key epochs covered (gap blocks)", f"{len(live['pq_key_epochs_gap_blocks'])}: {live['pq_key_epochs_gap_blocks'][0]:,} … {live['pq_key_epochs_gap_blocks'][-1]:,}"]], [120, 58]))
st.append(Spacer(1, 4))
st.append(tbl([["Negative test on real votes", "Rejected"]] + [[k[0].upper() + k[1:], f"<b>{v}</b>"] for k, v in neg.items()], [120, 58]))
if who:
    p, s = who["produced_by"], who["vote_signatures_by"]
    agg = lambda d, pre: sum(v for k, v in d.items() if k.startswith(pre))
    st.append(Spacer(1, 4))
    st.append(Paragraph(f"<b>Every sealing client takes part.</b> Over every 25th block from {who['range'][0]:,} to {who['range'][1]:,}:", P))
    st.append(tbl([["Client", "Blocks produced", "ML-DSA votes in certificates"],
                   ["XDPoSChain (n1–n4)", agg(p, "XDPoSChain"), agg(s, "XDPoSChain")],
                   ["Legacy XDC (n5)", p.get("legacy XDC n5", 0), s.get("legacy XDC n5", 0)],
                   ["geth (n6; joined by staking at ~block 10,770)", p.get("geth n6", 0), s.get("geth n6", 0)]], [90, 40, 48]))

st.append(Paragraph("5. Per-client evidence", H2))
er_txt = (f"replica of its 20200 copy (to block 24,296): {er['same']}/{er['n']} sampled blocks identical to XDPoSChain, legacy XDC and geth, incl. {er['pq']} PQ-certified" if er else
          "replica did not serve RPC in this run")
loc_txt = (f"chain 20250: {loc['checks']['QC fully valid']['pass']} PQ certificates verified, identical on XDPoSChain, geth, legacy XDC" if loc else "chain 20250 had not reached its PQ epoch at report time")
st.append(tbl([["Client", "Library vs NIST", "Live PQ consensus evidence (this run)", "Status"],
               ["XDPoSChain", ok(*g5), f"seals blocks and signs ML-DSA votes on 20200; certificates verified independently; {loc_txt}", "<b>PQ masternode</b>"],
               ["Legacy XDC", ok(*g5), "seals blocks and signs ML-DSA votes on 20200; same hashes on all sampled blocks", "<b>PQ masternode</b>"],
               ["geth", ok(*g5), "seals blocks and signs ML-DSA votes on 20200 after joining by staking; same hashes", "<b>PQ masternode</b>"],
               ["erigon", ok(*g3), er_txt + ". The laptop binary predates the 8 Dec two-writer fix and stalls on a fresh net (MDBX_EKEYMISMATCH); the fixed build ran on the Mac (resynced 0 → 51,898, hashes = n1)", "<b>PQ follower</b> (fixed build not re-run today)"],
               ["xOneGo", ok(*g5), "not re-run today: the Mac mini was offline. 8 Dec: hash and state root equal to n1 through PQ certificates", "PQ follower (earlier run)"],
               ["xOneRS", ok(*rs), "not re-run today (Mac offline). 8 Dec: synced to tip, hash/state root equal to n1, real-QC interop tests pass", "PQ follower (earlier run)"],
               ["reth", "–", "code written, not built", "not validated"]], [22, 26, 98, 32]))

st.append(Paragraph("6. Does it have a PQ devnet? PQ Tracker mapping", H2))
st.append(Paragraph("PQ Tracker (pqtracker.xyz/method, read 9 Dec 2026) stages each part separately. Its <b>Devnet</b> stage is "
                    "“running on a devnet, or in public code that others can run on a test network”; “a private prototype that only its builders can run does not count”. "
                    "XDC is not listed. Self-mapping:", P))
st.append(tbl([["Part", "What PQ Tracker asks", "XDC PQ devnet today", "Stage by its rules"],
               ["Consensus and VRF", "Validators sign with PQ keys, so finality no longer depends on elliptic curves", "Votes, timeouts, QCs and TCs are ML-DSA-44 only from the PQ fork; certificates verified above; no VRF in XDPoS 2.0", "<b>Devnet</b>: public code + one-command devnet (github.com/XDCIndia/XDC-PQ-devnet, install.sh / install.ps1, xpq)"],
               ["User accounts", "Users can move funds to PQ signatures", "ECDSA only", "Research"],
               ["Apps and contracts", "A native PQ verifier contracts can call", "No PQ precompile (the registry verifies PoP off-chain in the node)", "Research"],
               ["Retiring old keys", "Move or freeze funds behind exposed keys", "Nothing yet", "Research"],
               ["Data and DA proofs", "No elliptic-curve commitments", "Keccak and Merkle-Patricia tries; no KZG on these chains", "Not applicable"],
               ["Proofs and privacy / Bridges", "PQ-safe proofs, PQ bridge signatures", "No ZK proofs, no bridge on the devnets", "Not applicable"],
               ["Network and node keys", "PQ or hybrid session key exchange", "devp2p secp256k1 (not counted by PQ Tracker yet)", "Research"]], [26, 40, 60, 52]))
st.append(Paragraph("<b>Justification.</b> The consensus part meets PQ Tracker's Devnet definition on both of its alternatives: the devnets run (20200 for "
                    f"{live['head']:,}+ blocks with {6} PQ masternodes on three implementations), and the code is public and runnable by anyone in one command "
                    "(XinFinOrg/XDPoSChain public base + clients/xdposchain-pq.patch, built by install.sh/install.ps1). The design document is published with it; a header-v2 draft spec (signature sidecar, ~240 B headers) is written and not yet published.", BOX))

st.append(Paragraph("7. Compared with the xOne devnet report (8 Dec 2026)", H2))
st.append(tbl([["", "xOne devnet (chain 5053)", "XDC PQ devnet (20200 / 20250)"],
               ["Scheme", "ML-DSA-65 (cat. 3) + SLH-DSA in precompile", "ML-DSA-44 (cat. 2); FN-DSA and SLH-DSA variants on 20202 / 20201"],
               ["Consensus signatures", "Hybrid: ECDSA + ML-DSA on votes, timeouts and seals", "PQ only on votes, timeouts, QCs, TCs; seals ECDSA"],
               ["Validators / clients", "4 validators, one client", "6 masternodes; 3 sealing implementations + 3 follower implementations"],
               ["Key setup", "Per-role keys set at genesis, never rotated", "On-chain registry with proof of possession; set changes by staking each epoch"],
               ["Precompiles", "ML-DSA-65 0x0113, SLH-DSA 0x0115", "none"],
               ["Libraries vs NIST", "274/274 (ml-dsa, fips205)", f"circl {g5[0]}/{sum(g5)}, {g3[0]}/{sum(g3)}; fips204 {rs[0]}/{sum(rs)}; independent {ind[0]}/{sum(ind)}"],
               ["Live certificates verified", "81 hybrid QCs, 243 ML-DSA votes", f"{ch['QC fully valid']['pass']} PQ QCs, {ch['ML-DSA-44 vote signature valid (independent)']['pass']:,} ML-DSA votes"],
               ["Public code / devnet", "private", "public repo + one-command install"]], [36, 66, 76]))

st.append(Paragraph("8. Limits of this evidence", H2))
for t in ["Devnets of 5–6 masternodes, not mainnet or a public testnet; RPC not public.",
          "Net 20200 was checked from read-only replicas of its laptop copy (history to block 28,941); the live network on the Mac mini was offline during this run, so xOneGo and xOneRS rely on the 8 Dec run.",
          "Timeout certificates are not stored in headers and were not sampled; only QCs.",
          "Votes are ML-DSA-44 (NIST category 2). Block seals, transactions, accounts and node-to-node keys are ECDSA.",
          "Certificates grow linearly (≈ n × 2,420 B): fine at 6 masternodes, a blocker at mainnet scale until the header-v2 sidecar and pruning (draft spec) land.",
          "No CAVP/CMVP certificate and no audit. HashML-DSA and internal interfaces were not run through circl/fips204 because the protocol does not use them."]:
    st.append(Paragraph(t, B, bulletText="•"))

st.append(Paragraph("9. Reproduce", H2))
st.append(Paragraph("The kit is plain scripts: <font face='Courier'>acvp-circl</font> (Go, built against circl v1.6.5 and v1.6.3), <font face='Courier'>acvp-fips204</font> (Rust, fips204 =0.5.0), "
                    "<font face='Courier'>acvp_py.py</font> and <font face='Courier'>verify_live.py</font> (Python, dilithium-py 1.5.1 + pycryptodome). The live check uses read-only calls only "
                    "(eth_getBlockByNumber, eth_call on the registry, XDPoS_getMasternodesByNumber) and works against any of our devnets:", P))
st.append(Paragraph("<font face='Courier'>python verify_live.py --rpc http://127.0.0.1:38201 --rpc http://127.0.0.1:38205 --rpc http://127.0.0.1:38206 --from 4000 --max 300</font>", S))
doc.build(st, onFirstPage=footer, onLaterPages=footer)
print("wrote", OUT)
