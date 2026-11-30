# enwik10 streaming funnel — full body and authenticated prefix

The original 10,000,000,000-byte corpus has SHA-256 14a033c63a5d03eecdc205e8f7875ece7985a4d278877b0214980d5b3d675f52. Its source is recorded as the operator laptop; no verified hosted full-body locator was found. Do not replace it with repeated enwik9 or a different Wikipedia dump. The full run has not been performed in this lane.

Historical original full-body Quant rooms: 1,460,938 rooms, 4,675,001,600 room bytes, 11,687,504 stub bytes, 549,112 compressed key bytes. The earlier experiment restored the complete source hash, using key and rooms only. Total charged components 4,687,238,216 bytes before funnel header, or 3.7497905728 bits per original byte. The 3,200-byte retained-store address is not standalone compression.

The repository contains original 14,000 rooms and the key, sufficient to reconstruct the authentic first 95,823,079 bytes (SHA-256 65775c95ba220e9cc45bf6f2e80ce2ab738a78e1bb89ed9dbfa29f8a5980835b). The hosted prefix lane compares seven arms on this exact source: original Quant rooms and stream, original legacy VC65 k=10, gzip, bzip2, xz and zstd. Each arm verifies the source, creates an actual streaming FNL1 archive including all required components and source SHA-256, extracts it and restores byte-for-byte. The decoder is a pinned executable, not included in archive BPC. Quant's master key and stubs are paid; VC65 legacy float constants do not count as native no-float acceptance. Prefix scores cannot be labeled full enwik10.

## Full body on a machine with the original corpus

From this branch, install Rust 1.81 and the standard codec executables. Run:
```sh
bash contest/enwik10-build.sh quant_rooms
bash contest/enwik10-run.sh /absolute/path/to/enwik10 quant_rooms full
```
The full runner checks exact byte count and source SHA-256 before encoding and sufficient disk capacity (at least 30,100,000,000 free bytes after the source is present). Run each arm in a clean work directory, or remove generated work/extracted and work/archive.fnl between runs, retaining receipts separately. Supported full arms: quant_rooms, gzip, bzip2, xz, zstd. The original VC65 and Quant stream functions load the complete source in memory; the full runner deliberately holds them rather than silently changing their algorithms or comparing a chunked substitute. The original full-body VC65 test requires a separate high-memory, long-runtime plan. This script is not a declaration of completed full-corpus execution.

[Original full-body receipt](https://github.com/JesseBrown1980/Quant-anything-0-loss/blob/main/rust/RESULT-REPROJECT-ENWIK10-20261115.hbp).
