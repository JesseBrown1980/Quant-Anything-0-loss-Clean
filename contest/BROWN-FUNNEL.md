# Brown Ledger residual Funnel — authentic Wikipedia prefixes

New experimental adapter, not an accepted native port or a claim of compression gain. Pin P-NP PR #57 commit 8ff8dfe5d80f8b6ae023c8f21116a9e80743ea33 and Brown Ledger blob 7636a50f3602d6707d9d2b46c69ff5d34130bb61. Preserve all original functions; append a test-only adapter to the verified source. Original legacy Crown VC65 k=10 remains unchanged and is not an integer-only software acceptance result.

Input: exact 1,000,000 and 10,000,000 byte prefixes of the authenticated original 95,823,079-byte enwik10 prefix. Compare five actual archives:
1. direct XZ -9
2. direct Crown VC65
3. original complete BrownSlice records, with lengths and all original per-room SHA-256s, then XZ
4. new compact Brown-column layout, then XZ
5. same compact layout, then Crown.

The compact layout uses 729 rooms of 27 source bytes per block. Each nine-column room calls the original CenterColumn::freeze and ::play. It retains every center, both signed separations using original canonical signed varints, and every ternary remainder (five packed into one byte, reserved values rejected), with explicit source length, source hash and canonical zero padding. It is a new serialization, not the original per-room archive. It trades per-room SHA-256 for a full-source SHA-256; the complete original-slice arm retains the original hashes for a fair comparison. All framing and payload bytes are counted. Decoder executable and evidence costs are reported separately from archive size; this test does not benchmark trained models. Independent decoding invocation deletes the source and transformed originals first; requires matching SHA and exact length for every arm. Sixteen boundary roundtrips and eighty corruption/truncation negative controls precede the run; fan-in rechecks every result and minimum. Full 10 GB is a distinct ongoing experiment. No assertion of a Brown advantage until measured.
