# Collective of Crowns — full-corpus research protocol

Status: design; no combined compression result yet. Preserve original source bytes and the accepted individual tournament. The objective is a new learned collective predictor, not a concatenation of archives or selection of one winner.

## Source binding
Original Aether commit b793c6a294d5d12776bc371932e9ee29021c3cae:
- vc65.rs blob 308f0aa08d248add9bd8211159fb60c5295c0283
- vc28m.rs blob af02e1a69fdfb8af1b3dc76f8537a8d46789c931
- v8_r24.rs blob 9c5a854b174d716bf5d2e69569149b2443ad483e
- cm3ti_stack_1g.rs blob f7f50cf61bafacd1e32639b68b60693699ab03ba
Existing comparison run 47675399934. Accepted continuous glyph Crown run 47675451028.
These four byte experts expose Model::begin_symbol, predict_bit(c,j), update_bit(bit), update_symbol(s). predict_bit is mutable: identical predictions alone do not license shared mutable state. Original 16-bit probability convention P(bit=1). Use exact integer initialization constants from the accepted tournament.

## Mathematical controls
For ideal normalized sequence experts P_i(x), a uniform sequence mixture Q(x)=sum_i P_i(x)/m satisfies -log2 Q(x) <= min_i[-log2 P_i(x)] + log2 m. This is a log-loss bound, not an exact range-coder file-size guarantee. A global Bayesian mixture may simply concentrate on the strongest expert. To seek complementary gains, compare a fixed-share adaptive mixture and a causal context-specific gate (e.g. bit position, Trime class of a previously decoded byte, match confidence) against the global mixture and every original expert. Score actual paid archive bytes, not only estimated losses. Record full precision rules, rounding, saturation, floors, update order and reset policy. All hot-path arithmetic integer-only. Any context selector uses only decoded prefix and state available identically to encoder and decoder. Each expert receives the same observed bit and symbol, including when its vote is small. Do not use the current unknown byte to choose weights.

## Collective learning and function inheritance
Funnel the original expert predictions into one probability and one range-coded payload. Learn reliability by observed prediction outcomes, not by retaining multiple bodies. Preserve multiple experts as distinct seats until proven equivalent in both outputs and causal transitions. Omega CIPC47 phase-quotient applies only to certified equivalent boundary functions; no merging adaptive states based on phase or current probabilities alone. Trime organizes function interfaces, not source byte permutations. Use canonical shared immutable code/tables and exact recursive inheritance where proven; measure peak RAM and paid playback machinery. Two TBITS=28 experts each allocate at least 13*(2^28)*3 = 10,468,982,784 bytes in probability/count tables at k=10 before history and maps. Do not silently shrink the models or reset their state to fit hosted memory. Qualify exact default-initialized sparse paging or an adequately provisioned runner before full continuous fusion. Charge any persistent side information.

The accepted continuous glyph Crown uses a different alphabet and lookahead-dependent tokenization. It cannot be inserted into the byte-bit mixer as-is. Develop and verify a causal normalized byte-probability adapter (including possible segmentation ambiguity), or incorporate its learned dictionary as a separately measured causal expert. Do not claim that all Crowns have been fused until this bridge passes. Inventory and stage the remaining historical Crown family through the same interface; preserve each original configuration.

## Full acceptance
Canonical enwik9 1,000,000,000 bytes SHA256 159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc; continuous full corpus rather than reduced data pilot for final measurement. Keep individual accepted archives and the strongest control as fallback. Native Rust 1.81, forbid unsafe, integer Clippy gates, no Node in codec. Record one charged collective archive plus all decoder, bank, gate and required model dependencies, encoder/decoder time, memory, exact reconstruction and where applicable state equality. Independent network-isolated playback; no training/source reads. Compare with fully accepted individual paid BPC, not just payload. The 0.7 BPC target requires total retained <=87,500,000 bytes. No guaranteed improvement from combining correlated or inferior experts; only accept compression improvement after matched measured verification.
