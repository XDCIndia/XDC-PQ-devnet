# Post-quantum accounts for XDC: PQ transactions and verify precompiles

Status: implemented in XDPoSChain-pq (`clients/xdposchain-pq.patch`), tested on a local devnet
2026-12-09. Other clients: to port (see §7). Normative words MUST / SHOULD as in RFC 2119.

## 1. What it adds

| | Today | With `XDPoS.pqTxBlock` |
|---|---|---|
| Transaction signature | secp256k1 ECDSA (65 B) | also: ML-DSA-44, FIPS 204 (2,420 B) |
| Address | keccak256(ECDSA public key)[12:] | also: PQ address of an ML-DSA-44 key |
| Who can move a PQ address's funds | – | only the holder of its ML-DSA-44 key, by a PQ transaction |
| Contracts verifying PQ signatures | impossible | precompiles 0x0120, 0x0113, 0x0115 |

Consensus PQ signing (`pqConsensusBlock`) is independent of this and unchanged.

## 2. Activation

`config.XDPoS.pqTxBlock` (uint64). From that block on: the PQ transaction type is valid in blocks
and in the pool, and the three precompiles exist. Before it, or when unset, a PQ transaction has
no valid sender (`ErrTxTypeNotSupported`) and the precompile addresses are ordinary empty accounts.

## 3. PQ address

```
pqAddress(pk) = keccak256("XDC-PQ-ADDRESS" || pk)[12:]        pk = ML-DSA-44 public key, 1,312 bytes
```

The domain prefix makes a PQ address differ from the address an ECDSA key would derive, so no
secp256k1 key is known to control it. Funds reach a PQ address by any ordinary transfer.

## 4. PQ transaction (type 0x50)

EIP-2718 typed envelope:

```
tx       = 0x50 || rlp([chainId, nonce, gasPrice, gas, to, value, data, accessList, pubKey, signature])
sigHash  = keccak256(0x50 || rlp([chainId, nonce, gasPrice, gas, to, value, data, accessList, pubKey]))
signature = ML-DSA-44.Sign(sk, sigHash, ctx = "XDC-PQ-TX")      FIPS 204 pure mode; deterministic or hedged
sender   = pqAddress(pubKey)                                    after verifying signature
```

- `to` is empty for contract creation; `accessList` as EIP-2930 (may be empty); `gasPrice` legacy
  pricing (no fee caps in this version).
- The signed hash covers `pubKey`, so the sender address is part of what is signed.
- The context string `XDC-PQ-TX` keeps a transaction signature from ever verifying as a consensus
  vote (`XDPoS2-VOTE:<chainId>`) or a proof of possession (`XDPoS2-POP`), and vice versa.
- A node MUST reject the transaction if: chainId ≠ the chain's; pubKey is not 1,312 bytes or does
  not decode; signature is not 2,420 bytes or does not verify.
- JSON-RPC: `type: "0x50"`, `from` = PQ address, `v = r = s = 0x0`, plus `pubKey` and
  `pqSignature` (hex). Receipts are typed receipts with type 0x50.

### Gas

`intrinsic(PQ tx) = intrinsic(same tx as legacy) + TxPQGas`, `TxPQGas = 72,000`: the 3,732 bytes of key
and signature at the non-zero calldata rate (59,712) plus one ML-DSA-44 verification (~12,000). A
plain PQ transfer costs 93,000 gas. Devnet value; to be benchmarked before any mainnet use.

## 5. Verify precompiles

| Address | Scheme | Base gas | Input |
|---|---|---|---|
| `0x…0120` | ML-DSA-44 (FIPS 204) | 12,000 | `pk (1,312) ‖ sig (2,420) ‖ msg` |
| `0x…0113` | ML-DSA-65 (FIPS 204) | 16,000 | `pk (1,952) ‖ sig (3,309) ‖ msg` |
| `0x…0115` | SLH-DSA-SHA2-128s (FIPS 205) | 60,000 | `pk (32) ‖ sig (7,856) ‖ msg` |

- Gas = base + 6 × ⌈len(msg)/32⌉, charged before verification.
- Verification in pure mode with an **empty context**. Output: 32 bytes, `…01` valid, `…00` for
  anything else (wrong key, signature, message, short or garbage input). Never reverts.
- 0x0113 and 0x0115 match the Polygon Bor / xOne devnet precompiles (address, input, base gas), so
  contracts written for those run unchanged. 0x0120 is XDC's (ML-DSA-44, the scheme XDC uses).

**For contract authors:** check that the output equals 1; put your own domain into `msg` (chain id,
contract address, nonce or deadline) because the precompile adds no context; do not use signature
bytes as unique ids (hedged signing gives different valid signatures for one message).

**Can a precompile be tampered with?** No on-chain action can change it: it is native client code
at a fixed address, with no bytecode, storage, owner or upgrade path. Only a hard fork (new client
software on every node) changes it. The practical risk is two clients implementing it differently,
which is why every client must pass the vectors in §6.

## 6. Tests (XDPoSChain-pq)

- `core/types/tx_pq_test.go`: sign → sender = PQ address; 15 tamperings rejected (nonce, gas
  price, gas, to, to removed, value, data, access list, chain id, signature bit, cut signature,
  no signature, key bit, other key, short key); fork gating; binary and JSON round trips; typed
  receipt; context separation from consensus votes.
- `core/vm/contracts_pq_test.go`: each precompile returns 1 for a valid signature and 0 for 10
  tamperings; never errors; context-bound; gas formula; active only with `pqTxBlock`.
- Live devnet (chain 20250, 5 masternodes): PQ transfers mined both ways (93,000 gas, balances
  exact), RPC fields, same block on all nodes; precompile 0x0120 via `eth_call` 1 / 0 / 0 / 0 / 0;
  live node rejected 7 tampered or wrong-chain transactions and a replay. Signing done by
  `lib/pqtx.py` (dilithium-py), an implementation independent of the Go code.

## 7. Porting to other clients

Every client that follows a chain with `pqTxBlock` MUST implement §3–§5 identically, or it splits at
the first PQ transaction. Touch points (geth-family): tx type + decoding, signer (`MakeSigner`/
`LatestSigner`), pool type gate (type 0x50 does not fit a `uint8` type bitmap), intrinsic gas, the
access-list gate in the state transition (PQ txs carry one, independent of EIP-1559), typed receipts,
JSON-RPC fields, precompile set. Status: XDPoSChain done; legacy XDC, geth, erigon, xOneGo (Go,
circl) and xOneRS, reth (Rust, fips204) to do.

## 8. Not covered yet

- Moving funds out of exposed ECDSA addresses (a migration window, then freezing) — needs a policy
  decision.
- Fee caps (EIP-1559-style) for PQ transactions.
- Contract-account (smart wallet) flows built on the precompile.
- Staking, masternode owner and block seal keys are still ECDSA (a masternode can, however, be
  owned by a PQ address: the staking contract sees `msg.sender` = PQ address).
