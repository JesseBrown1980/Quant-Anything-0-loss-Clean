# Original Hugging Face and Mythos reverse controls

This independent lane complements, but does not alter, the full public 10 GB GitRAM benchmark in PR #2. It reads public model files only. No model uploads, changes, private credentials or Hugging Face paid compute.

- Inventory the actual Hugging Face Asolaria and Asolaria Aether file lists and resolve immutable revisions.
- On each repository, select the smallest GGUF with published LFS SHA-256 and size at most 64 MiB. If none exists, emit HOLD, not PASS. Verify downloaded size, SHA-256 and GGUF magic. Run the source-pinned original Path 2 driver with seven leaves; verify that two leaves hold, delete original and four leaves, recover with three, and compare to the source digest. Report three-leaf bytes plus explicit metadata charge. This establishes exact *model-file transport/recovery*, not inference or Wikipedia compression.
- Re-run the original Mythos star GGUF native Rust 1.81 tests, clippy, and complete frozen receipt comparison at the original repository commit. This demonstrates exact reversible trit dynamics, not reversal of the quantization map from original GGUF bytes.
- Full GitRAM Wikipedia reconstruction is independent of these tests. No trained-model compression improvement is claimed until an exact predictive encoder/decoder with residuals, pinned weights and paid model cost is actually tested.

The HF connector verified the repository identities but does not expose file listing through its available tools. Hosted public Hub metadata requests fill that gap.
