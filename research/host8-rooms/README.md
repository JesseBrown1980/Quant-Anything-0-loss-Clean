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

## Full enwik9 result: regression (run 48061913278)

`.github/workflows/host8-rooms-full-enwik9.yml`, pinned Rust 1.81, network-isolated PLAY, every root byte counted.
Both arms restored enwik9 exactly (SHA-256 159b8535...44bc).

| Full enwik9 | Paid bytes | BPC |
|---|---:|---:|
| Crown baseline (0-loss-testbed run 47604677831) | 170,647,184 | 1.365177 |
| `cold` (unchanged engine) | 170,648,242 | 1.365186 |
| `host8` (`omega70h8deep` as above) | 172,226,451 | 1.377812 |
| host8 - cold | +1,578,209 (+0.92%) | |

Engine output per 100 MiB (STREAM_CHECKPOINT lines in the FREEZE logs):
```
 MiB in    cold seg   host8 seg  seg diff   seg %   cum diff
    100  21,005,899  20,978,144   -27,755  -0.13%    -27,755
    200  20,373,605  20,537,789  +164,184  +0.81%   +136,429
    300  19,649,191  19,840,324  +191,133  +0.97%   +327,562
    400  19,359,478  19,560,160  +200,682  +1.04%   +528,244
    500  11,219,835  11,179,986   -39,849  -0.36%   +488,395
    600  12,235,778  12,401,679  +165,901  +1.36%   +654,296
    700  19,439,896  19,719,998  +280,102  +1.44%   +934,398
    800  18,725,930  18,971,366  +245,436  +1.31% +1,179,834
    900  17,745,521  17,996,326  +250,805  +1.41% +1,430,639
    953  10,143,092  10,287,934  +144,842  +1.43% +1,575,481
```
The small-sample gains did not transfer. Room meter at 1 GB: live 22.3M of 33.5M rooms (the two-thirds rule holds the
store at 2/3), 5.64 B rooms opened, 3.33 B emptied by collection. Each room is swept every 512,000 bytes, while the
store only turns over every ~6 MB, so collection, not space, decides what is forgotten: a context must recur three
times within about half a megabyte to survive.

## Scaled-pressure local test (2026-12-08)

31,250,000 bytes of the export-0.10 sample with engine tables 2^21 and rooms 2^20 (both 32x smaller: same bytes per
table slot and per room as full enwik9). `H8_SET` / `H8_TBITS` overrides in `make_h8.py`.

| Variant | Wire bytes | vs control |
|---|---:|---:|
| control | 6,507,944 | |
| Host 8 as pushed, collection rhythm scaled 32x (store held at 66.5%, as at 1 GB) | 6,493,632 | -0.22% |
| collection only ages counts, full buckets evict (`H8_GC_MODE=2`, `H8_EVICT_ANY=true`) | 6,497,036 | -0.17% |
| Host 8 as pushed, collection rhythm not scaled (16x gentler than at 1 GB) | 6,414,247 | -1.44% |

The collection rhythm is the biggest lever, but this test does not reproduce the outright 1 GB loss (and the 1 GB run
gained only -0.13% even on its first 100 MiB), so fixes are screened on the real corpus:
`.github/workflows/host8-screen-full-enwik9.yml` (encode only, one runner per variant: cold, gc16, gc4, age16, nogc,
big, big-gc16, deep5-gc16, inherit-gc16). New switches in `host8_rooms.rs` (defaults reproduce the pushed engine
byte for byte): `H8_GC_DIV`, `H8_GC_MODE`, `H8_FULL_NUM/DEN`, `H8_EVICT_ANY`, `H8_INHERIT`.

## Mixer C: confidence-selected weights (2026-12-09, screening)

`H8_MIXC=true` adds one more weight set to the engine's single-layer mixer, chosen by the bit position, the highest
context order whose current node has been seen at least twice (from the rooms' counts) and the match-length bucket
(8 x 44 rows). It starts at zero weight and learns with shift `H8_MIXC_SHIFT`. Off by default; the default build is
byte-identical to the pushed engine.

Local, first 4,194,304 bytes of enwik9, no-collection rooms at 2^25 (exact round trip for shift 15):

| Variant | Wire bytes | vs control 931,161 |
|---|---:|---:|
| no collection (`H8_GC_MODE=0,H8_EVICT_ANY=true`) | 926,096 | -0.54% |
| + mixer C, shift 14 | 922,432 | -0.94% |
| + mixer C, shift 15 | 919,817 | -1.22% |
| **+ mixer C, shift 16** | **918,912** | **-1.32%** |
| + mixer C, shift 17 | 919,287 | -1.28% |

Screening on full enwik9 against nogc-huge-b8 (162,685,906 B): arms huge-b8-mixc16 and huge-b8-mixc17.

## Accepted on full enwik9: 2^27 rooms, -4.49% (run 48255729486, 2026-12-09)

`H8_SET=H8_GC_MODE=0,H8_EVICT_ANY=true`, `H8_STORE_BITS=27` (134,217,728 rooms, 7.51 GiB = 8.06 GB peak, under
the Hutter Prize 10 GB limit), context orders 2-10 in rooms. Pinned Rust 1.81, network-isolated PLAY, every root byte
counted; both arms restored enwik9 exactly.

| Full enwik9 | Paid bytes | BPC | vs Crown baseline 170,647,184 |
|---|---:|---:|---:|
| `cold` (unchanged engine) | 170,648,242 | 1.365186 | +1,058 |
| `host8`, 2^25 rooms (run 48175105899) | 168,011,503 | 1.344092 | -2,635,681 (-1.54%) |
| `host8`, 2^26 rooms (run 48217725261) | 165,418,917 | 1.323351 | -5,228,267 (-3.06%) |
| **`host8`, 2^27 rooms** | **162,982,317** | **1.303859** | **-7,664,867 (-4.49%)** |

Room meter: all 134,217,728 rooms live, 18.18 B hits, 3.82 B opened, 3.69 B least-seen evictions, 0 refused.
FREEZE 2 h 03 m, PLAY 1 h 49 m (cold 1 h 37 m, 2 h 04 m).

The room store is generated empty at the start of FREEZE and of PLAY and discarded when each ends. It is never
part of the paid package (body.wire, player.xz, play.sh, SHA256SUMS); it costs memory and time only.

### Stacked screen at 2^27 rooms (run 48255729477, wire + packed player)

| Variant | Wire + player | vs nogc-huge 162,981,701 | Peak RSS |
|---|---:|---:|---:|
| **nogc-huge-b8**: 8-room buckets | **162,685,906** | **-0.18%** | 7.51 GiB |
| nogc-huge-deep5-b8 | 162,741,127 | -0.15% | 8.25 GiB |
| nogc-huge-deep5 | 162,973,772 | -0.005% | 8.25 GiB |

Next: acceptance of nogc-huge-b8 (`H8_BUCKET=8`). Doubling the store again (2^28) would need about 15 GiB, over the
10 GB limit, so further gains must come from the mixer and SSE stages.

## Accepted on full enwik9: double store, -3.06% (run 48217725261, 2026-12-09)

Same engine and settings as below with 2^26 rooms (`H8_STORE_BITS=26`). Both arms restored enwik9 exactly in the
network-isolated PLAY.

| Full enwik9 | Paid bytes | BPC | vs Crown baseline 170,647,184 |
|---|---:|---:|---:|
| `cold` (unchanged engine) | 170,648,242 | 1.365186 | +1,058 |
| `host8`, 2^25 rooms (run 48175105899) | 168,011,503 | 1.344092 | -2,635,681 (-1.54%) |
| **`host8`, 2^26 rooms** | **165,418,917** | **1.323351** | **-5,228,267 (-3.06%)** |

Room meter: all 67,108,864 rooms live, 17.57 B hits, 4.43 B opened, 4.37 B least-seen evictions, 0 refused.
FREEZE 2 h 14 m, PLAY 1 h 58 m.

### Stacked screen (run 48217725206, encode only, wire + packed player; peak RSS in GiB)

| Variant | Wire + player | vs nogc-big 165,418,301 | Peak RSS | Encode |
|---|---:|---:|---:|---:|
| **nogc-huge**: 2^27 rooms | **162,981,701** | **-1.47%** | 7.51 (8.06 GB) | 2:08:03 |
| nogc-big-deep5-b8 | 164,790,068 | -0.38% | 4.88 | 2:18:10 |
| nogc-big-b8 | 165,052,524 | -0.22% | 4.13 | 2:03:49 |
| nogc-big-deep5 | failed: four corrupted enwik9 downloads | | | |

Next (pushed together): acceptance of 2^27 rooms (under the Hutter Prize 10 GB limit), and a screen of nogc-huge-b8,
nogc-huge-deep5, nogc-huge-deep5-b8. The screen now downloads enwik9.zip once in a `fetch` job (cached, verified)
and hands it to every arm.

## Accepted on full enwik9: no collection passes, -1.55% (run 48175105899, 2026-12-09)

`host8-rooms-full-enwik9.yml` with `H8_SET=H8_GC_MODE=0,H8_EVICT_ANY=true`, 2^25 rooms, context orders 2-10 in rooms.
Pinned Rust 1.81, network-isolated PLAY, every root byte counted. Both arms restored enwik9 exactly
(SHA-256 159b8535...44bc).

| Full enwik9 | Paid bytes | BPC | vs Crown baseline |
|---|---:|---:|---:|
| Crown baseline (0-loss-testbed run 47604677831) | 170,647,184 | 1.365177 | |
| `cold` (unchanged engine) | 170,648,242 | 1.365186 | +1,058 |
| **`host8`, no collection passes** | **168,011,503** | **1.344092** | **-2,635,681 (-1.54%)** |
| host8 - cold | -2,636,739 (-1.55%) | | |

Room meter (identical in FREEZE and PLAY): all 33,554,432 rooms live, 16.89 B hits, 5.11 B opened from stubs,
5.08 B least-seen evictions, 0 refused, 0 collection passes. FREEZE 2 h 18 m, PLAY 1 h 49 m (cold: 2 h 16 m, 2 h 01 m).

### Combination screen (run 48175105900, encode only, wire + packed player)

| Variant | Wire + player | vs no-collection 168,010,887 | vs cold 170,647,626 | Peak RSS (GiB) | Encode |
|---|---:|---:|---:|---:|---:|
| **nogc-big**: 2^26 rooms | **165,418,301** | **-1.54%** | **-3.07%** | 4.13 | 2:06:19 |
| nogc-deep5: rooms for orders 6-10 only | 167,216,496 | -0.47% | -2.01% | 3.19 | 2:27:33 |
| nogc-b8: 8-room buckets | 167,628,571 | -0.23% | -1.77% | 2.45 | 2:05:34 |

Next (pushed together): acceptance run of nogc-big (`H8_STORE_BITS=26`), and a screen of stacked combinations:
nogc-big-deep5, nogc-big-b8, nogc-huge (2^27 rooms, about 8.4 GB, under the Hutter Prize 10 GB limit),
nogc-big-deep5-b8.

## Fix screening on full enwik9 (runs 48148352950 and 48149152496, 2026-12-08)

`.github/workflows/host8-screen-full-enwik9.yml`: full enwik9 encode per variant on its own runner (pinned Rust 1.81),
no PLAY. Ranked by wire + xz-packed player against the unchanged engine in the same screen.

| Variant (`H8_SET`, store bits, deep orders) | Wire + player | vs cold | Peak RSS | Encode |
|---|---:|---:|---:|---:|
| cold (unchanged engine) | 170,647,626 | | 2.43 GB | 2:12:17 |
| **nogc**: `H8_GC_MODE=0,H8_EVICT_ANY=true`, 25, 9 | **168,010,887** | **-1.55%** | 2.45 GB | 1:53:16 |
| deep5-gc16: `H8_GC_DIV=8192`, 25, 5 | 168,914,697 | -1.02% | 3.19 GB | 2:02:27 |
| big-gc16: `H8_GC_DIV=8192`, 26, 9 | 169,007,695 | -0.96% | 4.13 GB | 2:00:13 |
| big: defaults, 26, 9 | 169,369,251 | -0.75% | 4.13 GB | 2:06:57 |
| age16: `H8_GC_MODE=2,H8_EVICT_ANY=true,H8_GC_DIV=8192`, 25, 9 | 169,476,436 | -0.69% | 2.45 GB | 1:51:32 |
| gc16: `H8_GC_DIV=8192`, 25, 9 | 169,963,202 | -0.40% | 2.45 GB | 1:39:35 |
| gc4: `H8_GC_DIV=2048`, 25, 9 | 172,216,450 | +0.92% | 2.45 GB | 1:57:05 |
| inherit-gc16: `H8_GC_DIV=8192,H8_INHERIT=true`, 25, 9 | 173,804,402 | +1.85% | 2.45 GB | 1:52:04 |

Segment change vs cold per 100 MiB (STREAM_CHECKPOINT emitted bytes):
```
MiB in   cold seg          nogc  deep5-gc16    big-gc16        gc16   (segment change vs cold)
   100 21,005,899       -1.51%      -1.35%      -1.49%      -1.09%
   200 20,373,605       -1.62%      -1.29%      -1.20%      -0.78%
   300 19,649,191       -1.60%      -1.16%      -0.99%      -0.55%
   400 19,359,478       -1.61%      -1.17%      -0.95%      -0.53%
   500 11,219,835       -2.02%      -1.89%      -2.08%      -1.43%
   600 12,235,778       -1.04%      -0.03%      -0.65%      +0.79%
   700 19,439,896       -1.43%      -0.58%      -0.52%      +0.17%
   800 18,725,930       -1.55%      -0.96%      -0.73%      -0.21%
   900 17,745,521       -1.61%      -0.80%      -0.55%      -0.05%
  1000 10,143,092       -1.56%      -0.84%      -0.56%      -0.10%
```
What was wrong: the collection passes. Every 2,000 bytes they emptied rooms seen fewer than three times and halved
the counts of the rest, so contexts that recur less often than every few hundred KB were forgotten and the
two-thirds rule left a third of the store empty. With collection off and full buckets handing their least-seen room
to the new context (the store stays 100% occupied, nothing refused), the same 33.5M-room store beats the engine's
untagged tables in every segment. Inheriting old odds is clearly harmful. The no-collection engine round-trips the
4 MB enwik9 prefix exactly locally; its full acceptance run (isolated PLAY) is `host8-rooms-full-enwik9.yml` with
`H8_SET=H8_GC_MODE=0,H8_EVICT_ANY=true`. Combination screen in the same push: nogc-deep5, nogc-big, nogc-b8
(`H8_BUCKET=8`).

## Full enwik9

`.github/workflows/host8-rooms-full-enwik9.yml` runs `cold` and `host8` with the pinned Rust 1.81 build, the
authenticated enwik9 download, network-isolated PLAY, and every root file counted (wire, packed player, play.sh,
SHA256SUMS), against the 170,647,184-byte cold Crown baseline.
