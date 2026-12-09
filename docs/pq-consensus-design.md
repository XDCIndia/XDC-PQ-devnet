# Post-Quantum Signatures for XDPoS 2.0 Consensus — Design Doc

**Status:** Draft, design only (no code yet)
**Date:** 2026-12-04
**Base:** XinFinOrg/XDPoSChain `main` @ `03a7b9fcc` (2026-11-28)
**Scheme:** ML-DSA (FIPS 204, "Dilithium") via `github.com/cloudflare/circl`
**Inspired by:** leanEthereum pq-devnet-1 (PQ votes + naive aggregation)

---

## 1. Goal

Replace ECDSA with ML-DSA for **XDPoS 2.0 consensus messages**: votes, timeouts, and the
QC/TC certificates built from them. This mirrors pq-devnet-1's scope: PQ signing and
verification, plus naive aggregation (a list of individual signatures).

### In scope
- Vote and Timeout message signatures
- QuorumCert (QC) and TimeoutCert (TC) formats and verification
- An on-chain PQ public key registry for masternodes
- Fork gating, key handling, wire/size impact, test plan

### Out of scope (stays ECDSA)
- **Block header seal** (`Seal()` / `ecrecover()` in `engine_v2/utils.go`)
- **Transactions**, including staking txs to 0x88 and signing txs to 0x89
- devp2p node identity (secp256k1 ENR / RLPx handshake)

> ⚠️ **What this does and does not protect.** After this change a quantum attacker
> **cannot forge a QC or TC**, so cannot fake finality. They **can** still forge a
> block seal (propose in someone else's turn), forge transactions, and steal funds. This
> is a first step that hardens finality, not a full PQ migration. Section 11 lists the follow-ups.

---

## 2. Where ECDSA is used today (V2 consensus)

| Location | What it does |
|---|---|
| `core/types/consensus_v2.go` | `Signature []byte`; `Vote`, `Timeout`, `QuorumCert`, `TimeoutCert` hold 65-byte ECDSA sigs. The signer is **not** a field: it is recovered |
| `engine_v2/utils.go: signSignature` | Signs via `signFn` = `wallet.SignHash` (keystore, secp256k1). Wired in `eth/backend.go:710` |
| `engine_v2/utils.go: verifyMsgSignature` | `crypto.Ecrecover`, then address match against the masternode list, plus a low-S check |
| `engine_v2/utils.go: verifyAllSignatures` | Parallel verify; **dedupes by recovered address** |
| `engine_v2/utils.go: RecoverUniqueSigners` | Used by `verifyQC`; dedupes by recovered address |
| `engine_v2/engine.go: VerifyVoteMessage / VerifyTimeoutMessage` | Recovers the signer, then calls `SetSigner` |
| `engine_v2/engine.go: verifyQC`, `timeout.go: verifyTC` | Threshold check: `len(sigs) >= MasternodesLen * CertThreshold` |
| `engine_v2/vote.go / timeout.go` | Build QC/TC from the pool |
| `engine_v2/forensics.go` | Equivocation detection keyed on recovered signers |

**The core problem:** ML-DSA has **no public-key recovery**. Every place that currently
learns "who signed" from the signature itself must be told explicitly instead.

---

## 3. Parameter choice

| Scheme | Security | Public key | Signature |
|---|---|---|---|
| ECDSA secp256k1 (today) | classical only | 33/64 B | 65 B |
| **ML-DSA-44** | NIST level 2 | 1,312 B | **2,420 B** |
| ML-DSA-65 | NIST level 3 | 1,952 B | 3,309 B |
| ML-DSA-87 | NIST level 5 | 2,592 B | 4,627 B |

**Recommendation: ML-DSA-44.** Size is the binding constraint (§7), and level 2 matches
the category most PQ blockchain proposals target. Key it by a `scheme id` byte so a later
fork can move to 65/87 without another format change.

Why ML-DSA rather than leanSig (pq-devnet-1's choice):
- **Stateless.** No one-time key index to track, no "signed twice with the same key =
  key broken" risk after a crash or restore from backup. leanSig needs that bookkeeping.
- **Pure Go** (circl). No cgo or Rust toolchain in the XDC build.
- **Trade-off:** ~2.4 KB signatures, comparable to leanSig's. pq-devnet-1 picked a
  hash-based scheme partly because it suits SNARK-based aggregation later. ML-DSA does not
  aggregate well, so naive concatenation is the long-term ceiling unless the scheme changes.

**Domain separation:** use the FIPS 204 `ctx` parameter: `"XDPoS2-VOTE"`, `"XDPoS2-TIMEOUT"`,
and the chain ID in the signed message. Then a vote signature can never be replayed as a timeout,
or across chains.

**Randomized vs deterministic signing:** either is valid for consensus. Use **hedged
(randomized)** signing, the FIPS 204 default. Consequence: the same signer signing the same
message twice gives **different bytes**. Dedup must therefore be by signer identity, never
by signature bytes (see §5.3, and the geth one-key-quorum bug, which was exactly this mistake).

---

## 4. PQ public key registry

Because there is no recovery, verifiers need each masternode's ML-DSA public key.

### Options

| Option | How | Pros | Cons |
|---|---|---|---|
| **A. New system contract** (recommended) | New contract at a reserved address (e.g. `0x...0092`), injected into state at the fork block | No change to 0x88 storage layout; simple; a node can read it the same way it reads 0x88 at the gap block | One more system contract to maintain |
| B. Extend 0x88 XDCValidator | Add `mapping(address => bytes) pqKey` | One place for masternode data | 0x88 code is in genesis: changing it means a state-code swap at the fork, which is risky with this contract's storage history |
| C. Keys in the epoch-switch header | Checkpoint header extra carries all pubkeys | No contract | 108 × 1,312 B ≈ 142 KB per checkpoint header; duplicates data every epoch |

### Registry contract (option A) sketch

```solidity
// address: 0x0000000000000000000000000000000000000092 (0x90 is the XDC randomize contract)
mapping(address => bytes) public pqKey;      // candidate => ML-DSA-44 pubkey (1312 B)
mapping(address => uint8)  public pqScheme;  // 1 = ML-DSA-44

function registerPQKey(address candidate, uint8 scheme, bytes pk, bytes pop) external;
// require: msg.sender == candidate OR msg.sender == owner(candidate) in 0x88
// require: pk.length matches scheme
// pop (proof of possession) = ML-DSA sig over keccak(chainId || candidate || pk)
//   with ctx "XDPoS2-POP"; verified OFF-chain by nodes when reading the
//   registry (no ML-DSA precompile), and a key with a bad PoP is ignored.
```

- Storage per key: 41 slots, roughly 0.9M gas once. Fine.
- **Proof of possession** stops someone registering another node's public key as their own.
  Without signer recovery, that would otherwise let them claim another node's votes.
- **Key rotation:** allow `registerPQKey` again, but the new key only takes effect at the
  **next epoch's gap-block snapshot**. So within one epoch the key set is fixed.

> ⚠️ **Bootstrap caveat (blocking for real quantum safety):** registration is authorized
> by an **ECDSA** transaction. A quantum attacker who can forge that tx can register their own
> PQ key for a victim's masternode. Mitigations, in order of preference:
> 1. Once a PQ key is set, a rotation must be **signed by the old PQ key** (checked off-chain
>    by nodes the same way as the PoP). ECDSA alone can then never change it.
> 2. Register keys well before quantum attacks are practical. The scheme is only as safe
>    as the moment each key was first registered.

### Snapshot integration

`SnapshotV2` today holds `NextEpochCandidates []common.Address`. Extend the gap-block
snapshot step to also read the registry and store:

```go
type SnapshotV2 struct {
    Number              uint64
    Hash                common.Hash
    NextEpochCandidates []common.Address   `json:"masterNodes"`
    PQKeys              map[common.Address][]byte `json:"pqKeys,omitempty"` // post-fork only
}
```

`EpochSwitchInfo` gets a matching `MasternodePQKeys [][]byte`, **index-aligned with
`Masternodes`**. That alignment is what the signer bitmap in §5 relies on.

**Eligibility rule (post-fork):** a candidate with no valid registered PQ key (missing, wrong
length, or bad PoP) is **excluded from the masternode set** in `calcMasternodes`, the same way
penalized nodes are dropped today.

---

## 5. Message and certificate format

### 5.1 Versioning

Header extra already starts with a consensus version byte (`2` = V2). Post-fork headers use
**version `3`**, so old and new QC encodings never get confused. `ExtraFields_v2` decoding
dispatches on that byte.

### 5.2 Vote and Timeout

Add an explicit signer, because it can no longer be recovered:

```go
type VotePQ struct {
    ProposedBlockInfo *BlockInfo
    Signer            common.Address // NEW: explicit
    Signature         Signature      // ML-DSA-44, 2420 B
    GapNumber         uint64
}
type TimeoutPQ struct {
    Round     Round
    Signer    common.Address // NEW
    Signature Signature
    GapNumber uint64
}
```

Signed message: `keccak(rlp(VoteForSign{ProposedBlockInfo, GapNumber}) || chainId)` with ctx
`"XDPoS2-VOTE"` (and the same pattern for timeouts). This keeps the existing `VoteSigHash`
/ `TimeoutSigHash` inputs.

New p2p message codes (e.g. `VotePQMsg = 0xe3`, `TimeoutPQMsg = 0xe4`, `SyncInfoPQMsg = 0xe5`)
instead of reusing `0xe0..0xe2`. Old and new messages then can't be mis-decoded around the fork.

### 5.3 QuorumCert / TimeoutCert

```go
type QuorumCertPQ struct {
    ProposedBlockInfo *BlockInfo
    Signers           []byte      // NEW: bitmap over EpochSwitchInfo.Masternodes (108 bits = 14 B)
    Signatures        []Signature // in bitmap order, one per set bit
    GapNumber         uint64
}
type TimeoutCertPQ struct {
    Round      Round
    Signers    []byte
    Signatures []Signature
    GapNumber  uint64
}
```

Verification rules (replacing `RecoverUniqueSigners` + the `verifyMsgSignature` loop):
1. `popcount(Signers) == len(Signatures)`, otherwise invalid.
2. No bitmap bit at or past `len(Masternodes)`, otherwise invalid.
3. `popcount(Signers) >= MasternodesLen * CertThreshold`, otherwise invalid. Do this
   **before** any expensive verification (cheap DoS filter).
4. For each set bit `i`: `mldsa44.Verify(MasternodePQKeys[i], msg, ctx, sig)` must be true.
   Run them in parallel as today (errgroup / NumCPU).
5. Dedup comes **for free**: a bitmap cannot name the same signer twice. That structurally
   rules out the "one key forges a quorum" bug class.

The TC's round-to-epoch mapping stays as it is today (`verifyTC` already resolves the epoch).

### 5.4 Forensics

`forensics.go` equivocation detection compares signers across QCs. Post-fork, read signers from
the bitmap plus the epoch masternode list instead of recovering them. Equivocation evidence =
two valid ML-DSA signatures by the same index for conflicting messages in the same round.

---

## 6. Key management on the node

- The keystore (`accounts/keystore`) is secp256k1-only. Add a separate **PQ key file**:
  `--pq.keyfile <path>` (+ `--pq.password`), encrypted with the existing scrypt/AES
  keystore envelope, holding the ML-DSA-44 private key (2,560 B) or its 32-byte seed.
  **Store the seed:** it's smaller, and circl can derive the key from it.
- Add `Authorize(signer, signFn, pqSignFn)` (or a separate `AuthorizePQ`) on `XDPoS_v2`,
  wired in `eth/backend.go` next to the existing `XDPoS.Authorize(eb, wallet.SignHash)`.
- `signSignature` picks the ECDSA or PQ path based on whether the target block's epoch is
  post-fork.
- CLI helper: `XDC pqkey new|inspect|pop` prints the pubkey and the proof-of-possession blob
  needed for `registerPQKey`.
- Being stateless, ML-DSA has **no** "never sign twice" constraint. Restoring a node from
  backup is safe, unlike with leanSig.

---

## 7. Size and performance impact

Assumptions: mainnet 108 masternodes, CertThreshold 0.667 → **73 signatures per QC**,
2 s blocks → 43,200 blocks/day.

| | ECDSA (today) | ML-DSA-44 | ML-DSA-65 |
|---|---|---|---|
| One vote on the wire | ~0.2 KB | ~2.6 KB | ~3.5 KB |
| QC signatures per header | 4.7 KB | **176.7 KB** | 241.6 KB |
| QC data per day | 205 MB | **7.6 GB** | 10.4 GB |
| QC data per year | 75 GB | **~2.8 TB** | ~3.8 TB |
| Vote gossip per round (108 × 107 peers worst case, no dedup) | ~2 MB | ~30 MB | ~40 MB |

On the 5-node devnet (threshold → 4 sigs) a QC is ~9.7 KB, so **a prototype is easy. The
problem is mainnet scale.**

### Consequences that are **blocking** for mainnet
1. **Chain growth:** ~2.8 TB/year of QC signatures alone. That is not acceptable as-is.
2. **Header sync slows ~17×:** `eth/protocols/eth/handlers.go` caps a header response at
   `softResponseLimit = 2 MB`. At ~177 KB per header that is ~11 headers per response,
   instead of `maxHeadersServe = 192`.
3. **Block propagation:** every block carries ~177 KB more before any transactions.

### Mitigation: commit to signatures, carry them in a prunable sidecar (recommended)
- The header holds `QCSigRoot = keccak(rlp(Signatures))` plus the 14-byte bitmap, **not** the
  signatures themselves. The header is then only ~50 B larger.
- The signatures travel in a **QC sidecar** (new message, same role as a blob sidecar),
  fetched alongside the block body and verified against `QCSigRoot`.
- After finality (3-chain commit) plus a retention window (e.g. 2 epochs), a node may
  **prune** the sidecar. Nodes syncing from scratch trust the finalized headers by hash
  chain, the same trust model as snap sync.
- Archive nodes keep everything.

### Other mitigations, not chosen yet
- **Lower QC frequency:** only every Nth block carries a full QC. This changes the 3-chain
  commit rule, so it is a much bigger protocol change.
- **Real aggregation later:** a SNARK proving "≥ threshold valid ML-DSA sigs" (the
  direction lean Ethereum is taking with leanMultisig). This is research, not something for now.

### CPU
ML-DSA-44 verify in pure Go costs about as much as `ecrecover` (tens of µs). 73 verifies
per QC run in parallel are negligible at 2 s blocks. **Measure this in phase 1 (§9)**:
don't take the claim on trust.

---

## 8. Fork activation

- New config field in `params/config_xdpos.go`, on `XDPoSConfig` (block-based, not
  round-based): `PQConsensusBlock *big.Int`.
- **Must be an epoch-switch block** (`number % Epoch == 0`), checked in `CheckConfigForkOrder`.
  An epoch is then all-ECDSA or all-PQ, never mixed.
- **Which scheme applies:** determined by the epoch of the **block being voted on**
  (`ProposedBlockInfo`), not the current head. So the QC for the last pre-fork block is
  ECDSA, even when it is carried inside the first post-fork header. Spell this out in the
  verifier, because it is the classic place for fork-boundary bugs.
- **Readiness gate:** if, at the gap block before the fork, fewer than
  `ceil(MaxMasternodes * CertThreshold) + safety margin` candidates have valid PQ keys, the
  network would halt at the fork. Two choices:
  - (a) Social: don't schedule the fork until the registry has enough keys. Simple.
  - (b) Protocol: auto-postpone the switch by one epoch. More complex, and another source
    of chain-split risk.
  **Recommend (a).**
- The registry contract is deployed (state injection) **at least 2 epochs before**
  `PQConsensusBlock` so masternodes can register.

---

## 9. Implementation plan (phased)

| Phase | Work | Output |
|---|---|---|
| **0** | Add `circl` dependency; confirm the `sign/mldsa/mldsa44` API (`GenerateKey`, `SignTo(sk,msg,ctx,randomized,sig)`, `Verify(pk,msg,ctx,sig)`) in the version pinned | go.mod bump, small wrapper `crypto/pqsig` |
| **1** | Microbench: sign/verify cost; QC of 73 sigs build+verify; RLP sizes | numbers that replace the estimates in §7 |
| **2** | Types: `VotePQ`, `TimeoutPQ`, `QuorumCertPQ`, `TimeoutCertPQ`, extra version 3, RLP round-trip tests | `core/types` |
| **3** | Registry contract + state injection at fork; snapshot `PQKeys`; `EpochSwitchInfo.MasternodePQKeys`; PoP check; eligibility filter in `calcMasternodes` | `contracts/pqregistry`, `engine_v2/snapshot.go`, `epochSwitch.go` |
| **4** | Engine: sign path, `VerifyVoteMessage/TimeoutMessage`, `verifyQC/TC`, QC/TC building in `vote.go`/`timeout.go`, forensics | `engine_v2/*` |
| **5** | p2p: new msg codes `0xe3..0xe5`, `eth/bft` handlers (keep #3116's input bounds; add a max Signatures length = MaxMasternodes) | `eth/protocols/eth`, `eth/bft` |
| **6** | Node: `--pq.keyfile`, `XDC pqkey` subcommand, `AuthorizePQ` wiring | `cmd/XDC`, `eth/backend.go` |
| **7** | (Mainnet only) QC sidecar + `QCSigRoot` + pruning | new protocol messages, downloader changes |

The devnet prototype is phases 0–6. Phase 7 is only needed before mainnet.

---

## 10. Test plan

**Unit**
- ML-DSA wrapper: sign/verify, wrong ctx fails, wrong chainId fails, tampered message fails.
- QC: bitmap/signature count mismatch → reject; bit past the masternode count → reject;
  below threshold → reject **before** any verify; one bad sig → reject; signer with a missing
  PQ key → reject.
- Same signer signing twice (randomized → different bytes) is counted **once**. This is the
  regression test for the geth one-key-quorum bug class.
- Fork boundary: last pre-fork block's QC (ECDSA) inside the first post-fork header verifies;
  a PQ QC for a pre-fork block is rejected, and vice versa.
- Registry: bad PoP is ignored; rotation not signed by the old PQ key is ignored; rotation
  only takes effect at the next gap snapshot.

**Devnet (disposable, fresh genesis, NOT chain 20116)**
- 5 masternodes, fork at the first or second epoch switch after genesis.
- Before the fork: all 5 register PQ keys. Check the chain crosses the fork with no stall
  and the QC size in headers matches §7.
- One node fails to register: check it is excluded and 4/5 still reaches quorum.
- Two nodes fail to register: check the readiness rule (§8) catches it, or that the halt is
  understood and documented.
- Rolling restart across the fork (whole-committee restarts are a known halt trap, #2111).

**Interop**
- The ports (geth/erigon/reth/xone) must implement the same rules. Write the verification
  rules from §5.3 as a short language-neutral spec with test vectors (keys, messages, QC
  RLP), so each client can check against the same fixtures. pq-devnet-1 does the same with
  leanSpec.

---

## 11. What stays quantum-vulnerable after this change

| Component | Still ECDSA | Follow-up |
|---|---|---|
| Block seal | yes | Same treatment: ML-DSA seal, signer = coinbase, key from registry. +2.4 KB per header |
| Transactions / accounts | yes | Account abstraction or a new PQ tx type: a much larger, ecosystem-wide change |
| Registry bootstrap | ECDSA-authorized first registration | §4 mitigation (rotation needs the old PQ key) |
| devp2p identity | secp256k1 | Not consensus-critical. Lowest priority |

---

## 12. Comparison with pq-devnet-1

| | pq-devnet-1 | This design |
|---|---|---|
| Scheme | leanSig (hash-based, stateful) | ML-DSA-44 (lattice, stateless) |
| Aggregation | Naive concatenation | Naive concatenation + signer bitmap |
| Key setup | Pre-generated, fixed at genesis | On-chain registry with PoP; changes with the masternode set each epoch |
| Validator set | Fixed | Dynamic (0x88 staking), PQ key required to be eligible |
| Consensus | 3SF-mini | XDPoS 2.0 HotStuff (unchanged) |
| Spec | leanSpec (Python) | §5.3 rules + test vectors (to write) |

---

## 13. Open questions

1. **Registry address and deployment:** option A at `0x...0092`, or something else? This needs
   maintainer input.
2. **Is the sidecar (§7) acceptable**, or would maintainers rather accept the chain growth on
   testnet first and decide later?
3. **ML-DSA-44 vs 65:** is level 2 enough for XDC's threat model?
4. **Block seal in the same fork, or a later one?** Doing it together avoids a second fork,
   but roughly doubles the work.
5. Exact `circl` version: phase 0 confirms the API and licence (BSD-3).

---

## 14. Implementation status (2026-12-04, branch `pq-design`, uncommitted)

Phases 0–6 are implemented in `~/XDPoSChain-pq`. Phase 7 (sidecar) is not.

### What was built

| Phase | Files |
|---|---|
| 0 ML-DSA wrapper, key file | `crypto/pqsig/` (circl v1.6.5, `sign/mldsa/mldsa44`) |
| 1 Benchmarks | `crypto/pqsig/pqsig_test.go` |
| 2 Types + bitmap | `core/types/consensus_v2.go`, `consensus_v2_pq.go` |
| 3 Registry + snapshot keys | `contracts/pqregistry/` (Solidity + bytecode), `core/state/statedb_pq.go`, `engine_v2/snapshot.go`, `engine.go` (UpdateMasternodes, calcMasternodes, Finalize) |
| 4 Engine | `engine_v2/pq.go`, `vote.go`, `timeout.go`, `engine.go` (VerifyVoteMessage/TimeoutMessage, verifyQC) |
| 5 p2p bounds | `eth/bft/pq_bounds.go`, `bft_handler.go` |
| 6 Node + CLI | `--pq.keyfile`, `--pq.password`, `XDC pqkey new / inspect / register-calldata`, `eth/backend_pq.go` |
| Config | `params/config_xdpos_pq.go`: `XDPoS.PQConsensusBlock`, validation, JSON, equality, compat |

### Measured (phase 1, 3-core WSL)

| | time |
|---|---|
| ML-DSA-44 sign | 445 µs |
| ML-DSA-44 verify, key pre-parsed | **65 µs** |
| ML-DSA-44 verify, unparsed key | 212 µs |
| ECDSA ecrecover (today) | 138 µs |

Parsed keys are cached per gap snapshot, so PQ verification is cheaper than today's ECDSA path. This replaces the "tens of µs" estimate in §7.

### Where the code departs from this doc, and why

1. **No new p2p message codes and no extra version byte 3.** The PQ fields (`PQSigner`, `Signers`) are trailing `rlp:"optional"` fields on the existing types. When they are empty they are omitted, so pre-fork votes, QCs and headers encode **byte-for-byte as before** (test: `TestLegacyEncodingUnchanged`). Old nodes are cut off at the hard fork anyway.
2. **Fork rule is `GapNumber >= PQConsensusBlock`, and the fork height must be a gap block**, not an epoch-switch block. V2 epoch switches are round-based, so a block number cannot name one ahead of time. Gap blocks are block-number based and are exactly where the snapshot, and with it the key set, is taken. Every message and certificate already carries a `GapNumber`.
3. **Deterministic signing**, not hedged. An honest node re-sending a vote gives identical bytes, so the pool doesn't fill with copies. Dedup is still by signer index, never by bytes (test: `TestPQOneKeyCannotForgeQuorum` uses randomized signatures from one key).
4. **Registry keys are write-once.** Rotation needs the "signed by the old PQ key" rule from §4. Until then, ECDSA alone must not be able to replace a key.
5. **Registry deployment:** the code is injected in `Finalize` at `PQConsensusBlock − 2·Epoch` (block 1 if that would be earlier), unless the address already has code from genesis alloc.
6. **Proof of possession** binds the candidate address and public key, not the chain id. Vote and timeout contexts do include the chain id.
7. **Downgrade check added for TCs** (`checkTCDowngrade`). `verifyTC` never tied a TC's `GapNumber` to its round's epoch, so without the check a post-fork TC could be presented under a pre-fork gap number and verified as ECDSA. QCs were already safe, because `verifyQC` checks the gap against the epoch.
8. **Forensics** needed no change: on this `main` the equivocation-proof code is stubbed out.

### Tests

- New: 11 engine tests (`engine_v2/pq_test.go`), registry EVM round-trip (real bytecode → storage read-back → PoP), types compatibility and bitmap, pqsig, config validation, BFT bounds, CLI exercised by hand.
- Regression: full `consensus/tests/engine_v2_tests` passes (728 s), plus the engine_v2, utils, XDPoS, params, core/types, eth/bft and cmd/utils packages.

### Not done / open

- **No multi-node run across the fork yet.** Everything above is unit and package level. A disposable 5-node devnet that registers keys and crosses `PQConsensusBlock` is the next step (blocked on C: free space, ~5 GB).
- **Fork-boundary timeouts:** a TC formed at the round that switches into the first PQ epoch is the riskiest path and has no end-to-end test.
- Phase 7 (QC sidecar + pruning): still needed before mainnet sizes are acceptable.
- Key rotation; the other clients (erigon, reth, xone ports); a language-neutral spec with test vectors.
- Nothing is committed.
