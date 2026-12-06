# CIPC27 — complete source populations and next Crown

The previous CIPC26 tournament uses keys trained on the first 9.5 GB of Wiki10 (W and WA) and the complete 142-entry, 5,056,270,056-byte GGUF population (A and WA). It is a bounded/partitioned comparison. This new stage is separate and does not change its running jobs.

## Full populations

| Arm | Source bytes | Source boundary |
|---|---:|---|
| W | 10000000000 | one continuous ordered Wiki10 stream, all 20 authenticated parts |
| A | 5056270056 | every one of 142 pinned GGUF entries, reset two-byte context only between distinct entries |
| WA | 15056270056 | exact union of W and A observations with declared boundary resets |

Use all source bodies, not sample prefixes. Reconstruct Wiki10 from verified existing room artifacts and authenticate full ordered SHA b7419346497fd83c3eb6db5069b6c5f001fd28f6ff3791bbb08c29cd21c6a729. Authenticate each GGUF against the accepted CIPC04 individual admission manifest; duplicate bodies remain distinct training exposures. No raw bodies retained in published artifacts.

Retain checked u64 binary occurrence counts for each exact order-two context and bit prefix. For the specified stream boundaries, the joint sufficient statistic is C_WA=C_W+C_A, before nonlinear probability quantization. This is addition of observations, not set-union cancellation of evidence. Derive the exact original probability keys using the original integer emulation of the 53-bit rounding rule. A key must equal the previously accepted A-all key. An independent Python integer-only checker verifies every count pair, every quantized probability, mass conservation, parent hashes, and the packed source manifests. No claim of nonlinear Crown state equivalence or GGUF neural weight merging.

## Next Crown and second-stage compression

After independent acceptance, compare Crown-W, Crown-A and Crown-WA (plus cold reference) on identical ordered input and report cross-domain and joint costs separately. Full-source training makes same-source compression evaluations in-sample, not holdout generalization. Use a genuinely separate source for transfer claims. Preserve every source boundary, identity and multiplicity, and include keys, decoder and manifests in paid archive sizes.

The continuous Crown requires an audited 64-bit match position migration, streaming range coder and safe disk-backed history or exact resumable predictor state. The existing 500 MB partitioned benchmark resets adaptive state, whereas this stage does not reset Wiki context counts between parts. The two-byte statistics are not a full persistent Crown state. Do not claim that the existing Crown can safely run uninterrupted through 15 GB before these gates pass.

The proposed second-generation Crown operates on accepted first-generation lossless archives and required decoding knowledge, not just their hashes or probability keys. Preserve source identities and the full reconstruction chain. Compare (1) no second pass, (2) new Crown over packed first-pass archive bodies, (3) a shared-function/recipe representation where exact certificates permit. Charge both layers' required metadata, decoder and dictionaries once, with exact SHA reconstruction of the original first-layer archives followed by original source bodies. Select the second pass only when it yields a smaller paid result. Already compressed streams may have little remaining redundancy. No second-pass compression ratio or continuous 15 GB Crown result is claimed here.

Persist accepted count freezes, keys, independent receipts and second-generation archive roots on GitHub/Drive under the existing ledger rules. Hosted artifacts are temporary staging; automatic permanent Drive archive and read-back verification remain separate obligations.
