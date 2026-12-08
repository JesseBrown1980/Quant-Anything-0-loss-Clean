# Host 8 stubbed rooms inside the Crown engine

Date: 2026-12-08. Parent: b26c581c5360a709fb2d24599772180a41240a53. The control is the unchanged pinned engine
(`research/omega-cipc70/build.sh` -> `omega70`, VC65 from Quant-anything-0-loss e979ebe, TBITS 26, k = 10).

## What the rooms are

Taken from Host 8 / HEB-C ([qoled-internet-HEB-C-revisted-HTTP---free-0-hbi-hbp-sha-sh-hash](https://github.com/JesseBrown1980/qoled-internet-HEB-C-revisted-HTTP---free-0-hbi-hbp-sha-sh-hash)
@ 06bcd69) and the Book of Laws copy in that repository:

- **Generated store.** FREEZE and PLAY each generate the same store of empty stub rooms at start. Nothing about the
  store is shipped.
- **Virtual addresses.** `virtual_id = (ordinal mod 23,000,000,000) * 1,000,003 mod 23,000,000,000` (HEB-C 23B
  portal). The physical store is `virtual_id` modulo the bucket count, four tagged rooms per bucket.
- **Stubs open on first use.** A context with no room opens an empty stub. A room holds one nibble of the next byte
  (15 binary-tree nodes, 16-bit probability and count each).
- **Filled only from decoded bytes.** Room keys use only history the decoder has already reproduced, and rooms learn
  with the engine's own count-adaptive rate after each bit. PLAY rebuilds every room exactly, so room contents
  cost zero stored bytes ("identity from position costs zero stored bytes; memories cost").
- **Garbage collection.** Every 2,000 bytes a pass sweeps the next 1/256 of the store. Rooms seen at least 3 times
  are kept (their count halved, so stale rooms eventually leave); rooms seen fewer times are emptied. A new
  context may evict only a room seen fewer than 3 times. Two-thirds rule: a pass collects only when more than two
  thirds of the store is occupied.
- **Integer only.** The LLVM-IR float check in `build.sh` passes; `address-check` and `prism-check` pass.

## Arms

`make_h8.py` derives the room source from the pinned control source by exact, counted replacements. Every other
model, mixer, SSE stage and the coder are unchanged.

- `omega70h8` (add-on): two extra room lanes, last 12 bytes and last three words, each feeding a confident input
  (node seen >= 3 times) and a young input to the mixer. 4,194,304 rooms.
- `omega70h8deep` (default `H8_DEEP_ORDERS=9`, `H8_STORE_BITS=25`): the engine's context orders 2-10 move from
  untagged 2^26 tables into one 33,554,432-room Host 8 store, plus the two add-on lanes. Same memory as the control.

## Toolchain check (Rust 1.81.0)

Rust 1.81.0 and Clippy 0.1.81 from Ubuntu 24.04 (`rustc-1.81`, `cargo-1.81`, `rust-1.81-clippy`), via
`H8_RUST_BIN=/usr/lib/rust-1.81/bin bash research/host8-rooms/build.sh` with the pinned flags:

- control, add-on and deep engines build; float IR check, `address-check` and `prism-check` pass;
- the room builds emit exactly the same Clippy 1.81 warning set as the unchanged control (11 lint warnings, all
  in the existing engine, range coder, history and wrapper code); the room code adds none;
- 4,194,304-byte enwik9 prefix: 1.81-built control and deep engines write byte-identical wires to the 1.97
  builds (931,161 B and 926,161 B), and the 1.81 deep engine decodes back to SHA-256 5ba647fe...2f77;
- `research/omega-cipc68`: `cargo clippy --release -- -D warnings` and `cargo test --release` (9 tests) pass on 1.81.

The measurements below were made with Rust 1.97 builds; the 1.81 builds give identical output.

## Local measurements (2026-12-08, 2 cores)

First 4,194,304 bytes of enwik9 (= enwik8 prefix, SHA-256 5ba647fe...2f77). Every arm decoded back to that hash.

| Arm | Wire bytes | vs control | Peak RAM | Encode s |
|---|---:|---:|---:|---:|
| control `omega70` | 931,161 | | 2.51 GB | 49 |
| add-on rooms, GC every pass | 929,450 | -0.18% | 2.74 GB | 37 |
| add-on rooms, two-thirds rule | 929,047 | -0.23% | 2.74 GB | 48 |
| add-on + 16-byte lane | 928,955 | -0.24% | | 52 |
| add-on, confident/young split (`omega70h8`) | 928,985 | -0.23% | 2.74 GB | 55 |
| deep: orders 6-10 in 16.8M rooms | 927,125 | -0.43% | 2.42 GB | 46 |
| deep: orders 4-10 in 16.8M rooms | 927,307 | -0.41% | 2.03 GB | 38 |
| deep: orders 6-10 in 33.6M rooms | 926,506 | -0.50% | 3.31 GB | 47 |
| **deep: orders 2-10 in 33.6M rooms (`omega70h8deep`)** | **926,161** | **-0.54%** | **2.54 GB** | **36** |

Packed player (`xz -6`): control 811,708 B; add-on 813,836 B; deep 814,164 B (+2,456 B).

The 4 MB prefix was used to choose the settings, so it is not a held-out score. Held-out check: a separate
95,823,079-byte Wikipedia XML sample (newer dump, export-0.10, SHA-256 65775c95...835b), never used for tuning.
Decode restored it exactly.

| 95,823,079-byte held-out sample | Wire bytes | bpc | Wire + packed player |
|---|---:|---:|---:|
| control `omega70` | 18,337,357 | 1.5309 | 19,149,065 |
| `omega70h8deep` | 18,205,343 | 1.5199 | 19,019,507 |
| change | -132,014 (-0.72%) | | -129,558 (-0.68%) |

Room meter on that run: 1,499,550,626 hits, 605,955,679 rooms opened from stubs, 3,713 GC passes, 343,946,375
rooms freed, 102,902,846 kept. Encode 854 s, decode 857 s, peak RSS 2.56 GB on one core.

For reference, the CIPC72 arm C glyph prefilter on the same sample was +21.4% (22,258,184 B) and `xz -9` is
22,842,724 B.

## Full enwik9

`.github/workflows/host8-rooms-full-enwik9.yml` runs `cold` and `host8` with the pinned Rust 1.81 build, the
authenticated enwik9 download, network-isolated PLAY, and every root file counted (wire, packed player, play.sh,
SHA256SUMS), against the 170,647,184-byte cold Crown baseline. Not yet run.
