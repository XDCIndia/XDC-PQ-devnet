# XDPoS PQ header v2 and QC signature sidecar — specification (draft)

Status: draft for review, 2026-12-09. Nothing implemented yet.
Applies to: every client that follows a PQ XDPoS 2.0 chain (XDPoSChain, legacy XDC, geth,
erigon, xOneRS, xOneGo, reth). Normative words MUST / SHOULD as in RFC 2119.

## 1. Goal

With ML-DSA-44 votes, a QC carries one 2,420-byte signature per signer. On a 108-masternode
network (threshold 73) every header grows by ~177 KB, ~2.8 TB per node per year at 2 s blocks.

This spec makes the header ~240 bytes and keeps chain growth from consensus at a few GB per year:

| | Header | Per node per year (2 s blocks) |
|---|---|---|
| ECDSA QC today (73 × 65 B) | ~5.3 KB | ~84 GB |
| ML-DSA QC in the header (today's PQ devnets) | ~177 KB | ~2.8 TB |
| **Header v2 (this spec)** | **~240 B** (+2,160 B on epoch-switch blocks) | **~3.8 GB** headers + ~3 GB kept epoch QCs + a ~320 MB rolling window |

It does this by (a) moving QC signatures out of the header into a prunable sidecar committed by
a hash, (b) dropping QC fields that are derivable, (c) dropping Ethereum header fields XDPoS
does not use, and (d) dropping the proposer seal, which the child block's QC makes redundant.

Vote and timeout messages, their signed hashes (`VoteSigHash`, `TimeoutSigHash`) and the PQ key
registry do not change. A QC's signatures are byte-for-byte the same as today; only where they
are stored changes.

## 2. Activation

- New chain config field `XDPoS.pqHeaderV2Block` (uint64, 0 = disabled).
- It MUST be an epoch-switch block of XDPoS V2, and MUST be ≥ the first block of the first PQ
  epoch (all QCs at and after it are PQ QCs with a signer bitmap). Config validation rejects
  anything else.
- Blocks with `number ≥ pqHeaderV2Block` use header v2. Earlier blocks keep their format
  forever; their hashes do not change.

## 3. Header v2 encoding

A header v2 is the RLP list:

```
HeaderV2 = [
  Version      uint8     = 2
  ParentHash   bytes32
  Coinbase     bytes20   the round leader
  Root         bytes32   state root
  TxHash       bytes32
  ReceiptHash  bytes32
  Number       uint64
  GasLimit     uint64
  GasUsed      uint64
  Time         uint64
  BaseFee      uint256
  Round        uint64    this block's XDPoS round
  ParentRound  uint64    round of the parent (the block the QC certifies)
  Signers      bytes     QC signer bitmap, as QuorumCert.Signers today
  QCSigRoot    bytes32   keccak256(rlp(QC signatures)), see §5
  Validators   bytes     epoch-switch blocks: next masternode list (20-byte addresses); else empty
  Penalties    bytes     epoch-switch blocks: penalized addresses; else empty
]
hash(header) = keccak256(rlp(HeaderV2))
```

Decoding: a legacy header's first RLP element is a 32-byte string (ParentHash); a v2 header's is
the single byte `0x02`. Decoders MUST dispatch on that and MUST reject a v2 header below
`pqHeaderV2Block` or a legacy header at or above it.

Integers use canonical RLP (no leading zeros). Typical size: ~240 bytes; epoch-switch blocks
add the masternode list (≤ 108 × 20 B), amortized ~2.4 B per block.

### 3.1 Removed fields and what replaces them

| Legacy field | Bytes | In v2 |
|---|---|---|
| `extraData` (version byte + round + QC with signatures) | 2.5–177 KB | `Round`, `ParentRound`, `Signers`, `QCSigRoot`; signatures in the sidecar |
| `logsBloom` | 256 | Dropped. Nodes build their log index from receipts |
| `validator` (ECDSA seal) | 65 | Dropped; see §6. A PQ seal would have been 2,420 B |
| `sha3Uncles` | 32 | Dropped (always the empty-uncles hash) |
| `mixHash`, `nonce`, `difficulty` | 41 | Dropped (unused by XDPoS V2) |
| QC `ProposedBlockInfo` (hash, round, number), `GapNumber` | ~60 | Derived, §4 |

### 3.2 JSON-RPC

`eth_getBlockByNumber` / `ByHash` and `eth_getHeader*` keep every legacy JSON field so wallets,
SDKs and explorers keep working:

| Field | Value for v2 headers |
|---|---|
| `hash` | the v2 hash (§3) |
| `logsBloom` | bloom computed from the block's receipts |
| `sha3Uncles` | empty-uncles hash |
| `mixHash` | zero hash |
| `nonce` | `0x0000000000000000` |
| `difficulty` | `0x1` |
| `extraData` | `0x` |
| `validator` | `0x` |
| new: `headerVersion`, `round`, `parentRound`, `qcSigners`, `qcSigRoot` | as in the header |

Tools that recompute a block hash from JSON fields (light clients, bridges, ethstats/SkyNet, the
dora `xdpos-beacon` adapter) MUST implement §3 for v2 blocks.

## 4. The QC in a v2 header

The QC carried by block `B` certifies `B`'s parent `P`. Its fields are reconstructed, not stored:

```
QuorumCert(B) = {
  ProposedBlockInfo: { Hash: B.ParentHash, Round: B.ParentRound, Number: B.Number - 1 },
  GapNumber:         GapBlockNumber(epochSwitchNumber(P)),     // as verifyQC already requires
  Signers:           B.Signers,
  Signatures:        sidecar(B)                                // §5, checked against B.QCSigRoot
}
```

A v2 header is valid only if (in addition to all existing XDPoS V2 header rules that do not
reference removed fields):

1. `Version == 2` and `Number ≥ pqHeaderV2Block`.
2. `ParentRound == round(P)` and `Round > ParentRound`.
3. `Signers` is well formed for the committee of `P`'s epoch: length `ceil(N/8)`, no bits set at
   index ≥ N, popcount ≥ the certificate threshold for N.
4. `Coinbase == leader(Round)` of the epoch of `B` (the rule the seal check enforces today).
5. If `B` is an epoch switch: `Validators` and `Penalties` equal what the engine computes from the
   gap snapshot, as today. Otherwise both are empty.
6. If the node holds the sidecar of `B` (always, for blocks inside the retention window and for
   epoch checkpoints, §5.3): `keccak256(rlp(Signatures)) == QCSigRoot`, the list length equals
   popcount(`Signers`), and each signature verifies under the registered PQ key of its bitmap
   member over `VoteSigHash({ProposedBlockInfo, GapNumber})`.

Rewards and any other logic that needs QC signer identities use `Signers` (the bitmap), which is
never pruned.

## 5. QC signature sidecar

### 5.1 Content and commitment

`Signatures` is the ordered list of ML-DSA signatures, one per set bit of `Signers`, in index
order — exactly `QuorumCert.Signatures` today. `QCSigRoot = keccak256(rlp(Signatures))`.

### 5.2 Wire protocol (eth subprotocol, new version)

- `NewBlock` / block announcement for a v2 block carries the sidecar and the proposal envelope (§6).
- `GetQCSigs { requestId, [blockHash...] }` → `QCSigs { requestId, [[blockHash, Signatures]...] }`.
  A response entry MUST hash to the header's `QCSigRoot`; a peer that serves a mismatching
  sidecar is dropped.
- Header/body sync of recent blocks fetches sidecars alongside bodies. A block inside the
  retention window MUST NOT be imported as valid without its verified sidecar.

### 5.3 Retention and pruning

- **Window:** a node keeps the sidecar of every block until that block is committed (3-chain rule)
  and `R` further epochs have passed. Default `R = 2` (1,800 blocks; ~320 MB at 108 masternodes).
- **Epoch checkpoints, kept forever:** the sidecar of every epoch-switch block (its QC certifies
  the last block of the previous epoch, signed by the previous committee). 48 per day at 2 s
  blocks, ~3 GB/year at 108 masternodes. A node syncing from genesis can verify one QC per epoch.
- **Archive nodes** (`--qcsigs.retain=all`) keep every sidecar.
- **Syncing past pruned history:** blocks older than the window are accepted on the hash chain
  plus their epoch checkpoint QC and bitmap threshold (rule 3), without per-block signature
  verification. This is the trust model of snap sync / a weak-subjectivity checkpoint and MUST be
  documented to operators. A node that wants full verification syncs from an archive peer.

## 6. Proposals without a seal

- The block hash is certified by the QC in its child; that is what makes a block final, so the
  header itself needs no signature.
- To stop anyone gossiping fake blocks for a round, the leader wraps each new block in a
  **proposal envelope**: `{ blockHash, round, signature }`, signed with the leader's registered PQ
  key over `keccak256(rlp([chainId, blockHash, round]))`. Peers verify it before relaying or
  importing an uncertified tip block, and drop peers that send invalid ones.
- Envelopes are not part of the block. Nodes keep them in the sidecar store for the retention
  window, so two envelopes from one leader for the same round with different block hashes are
  evidence of equivocation (forensics, penalties).
- ML-DSA-44 envelope: 2,420 B per block on the wire, never in long-term storage.

## 7. What else must change

| Component | Change |
|---|---|
| Header type / hashing / RLP | §3, every client |
| Engine verifyHeader / verifyQC | read QC from v2 fields + sidecar; drop seal checks for v2 |
| Miner / proposer | build v2 headers, attach sidecar + envelope |
| eth protocol | new version with sidecar messages; envelope on announcements |
| Storage | sidecar table + pruning job; epoch checkpoint flag |
| Log filtering | index from receipts (no header bloom) |
| JSON-RPC | §3.2 |
| Forensics | read signatures from the sidecar; envelopes for proposer equivocation |
| dora `xdpos-beacon`, ethstats, SkyNet, explorers | v2 hashing and fields |

## 8. Test vectors (to publish under `docs/vectors/header-v2/`)

1. Encoding and hash of: a normal v2 header; an epoch-switch v2 header (Validators, Penalties);
   the first v2 block (`pqHeaderV2Block`).
2. `QCSigRoot` for a 4-signer and a 73-signer signature list.
3. `GapBlockNumber(epochSwitchNumber)` for blocks around epoch and gap boundaries.
4. Bitmaps: valid; below threshold; bit beyond N; wrong length; duplicate-free by construction.
5. Envelope signing hash and a valid envelope.
6. Rejections: legacy header ≥ activation; v2 header below activation; `Round ≤ ParentRound`;
   wrong `ParentRound`; wrong leader in `Coinbase`; sidecar hash mismatch; sidecar length ≠
   popcount; a signature from a non-member key.

Every client MUST pass the same vectors before a shared devnet activates v2.

## 9. Rollout

1. XDPoSChain-pq: sidecar + pruning on today's header format (stand-alone win; header stays
   legacy but extraData drops to ~100 B).
2. XDPoSChain-pq: header v2, envelopes, RPC (§3.2). Local devnet via `xpq` crossing
   `pqHeaderV2Block`.
3. Vectors (§8), then geth and legacy XDC ports; mixed-client devnet across the fork.
4. erigon, xOneRS, xOneGo, reth; dora adapter.

## 10. Open questions

- Retention `R`: 2 epochs keeps disks small; longer helps late forensics.
- Keep `Coinbase` (20 B) or derive it from `leader(Round)`? Kept here: the EVM `COINBASE` opcode
  and rewards read it, and the saving is small.
- Envelope scheme: ML-DSA-44 (as votes) or FN-DSA (666 B) once FIPS 206 is final.
- Should `Validators` on epoch-switch blocks also move behind a hash? ~2.4 B/block amortized;
  not worth it now.
- `logsBloom` over RPC: computing it from receipts costs a receipt read per block request.
