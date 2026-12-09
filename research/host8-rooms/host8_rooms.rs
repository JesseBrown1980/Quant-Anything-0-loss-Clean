// ---- Host 8 stubbed rooms: a live room model used identically by FREEZE and PLAY ----
// Source of the design: HEB-C HTTP-0 virtual portal (virtual_id = ordinal * 1,000,003 mod 23,000,000,000,
// zero allocation for unoccupied rooms) and the Book of Laws garbage-collection rule (GC every 2,000
// messages; keep what recurs at least three times, throw away what appears once).
// The room store is generated empty at the start of every run. Rooms are filled only from bytes the
// decoder has already reproduced, so their contents are never stored. Integer arithmetic only.
const H8_VIRTUAL: u64 = 23_000_000_000;
const H8_STRIDE: u64 = 1_000_003;
const H8_BITS: u32 = 22;
const H8_ROOMS: usize = 1 << H8_BITS; // physical room slots (stubs until used)
const H8_BUCKET: usize = 4;
const H8_NODES: usize = 16; // one nibble of the next byte: binary tree nodes 1..15
const H8_GC_EVERY: usize = 2000; // bytes between garbage-collection passes
const H8_GC_DIV: usize = 256; // passes per full sweep of the store (256 -> whole store every 512,000 bytes)
const H8_GC_SLICE: usize = H8_ROOMS / H8_GC_DIV; // rooms swept per pass
const H8_KEEP: u16 = 3; // rooms seen at least this often survive a pass
// GC mode 1 (Book): when the store is more than H8_FULL_NUM/H8_FULL_DEN occupied (two-thirds rule), a pass
// empties rooms seen fewer than H8_KEEP times and halves the count of the rest.
// GC mode 2 (age): a pass never empties rooms; it only halves counts, and a full bucket gives its least-seen
// room to the new context. GC mode 0: no passes.
const H8_GC_MODE: u8 = 1;
const H8_FULL_NUM: usize = 2;
const H8_FULL_DEN: usize = 3;
// When every room in a bucket has been seen at least H8_KEEP times: false = refuse the new context (Book),
// true = evict the least-seen room anyway.
const H8_EVICT_ANY: bool = false;
// Reopening an evicted room: false = blank odds, true = keep the previous odds and counts as a prior.
const H8_INHERIT: bool = false;
// Mixer C (confidence-selected weights): an extra weight set chosen by the bit position, the highest context order
// whose current node has been seen at least twice, and the match-length bucket. Starts at zero weight.
const H8_MIXC: bool = false;
const H8_MIXC_PROF: usize = 11 * 4;
const H8_MIXC_SHIFT: i32 = 15; // learning-rate shift for mixer C (engine mixer B uses 15, mixer A 14)
const H8_LANES: usize = 2; // lane 0: last 12 bytes; lane 1: last three words
const H8_ORDER: usize = 12;
// Each lane feeds two mixer inputs: one for nodes seen at least H8_KEEP times, one for younger nodes.
const H8_INPUTS: usize = 2 * H8_LANES;
// Deep mode: the engine's context orders above H8_TABLE_ORDERS live in rooms instead of untagged tables.
const H8_DEEP: usize = 0;
const H8_TABLE_ORDERS: usize = 10;
const H8_ALL: usize = H8_LANES + H8_DEEP;
const H8_NONE: usize = usize::MAX;

struct Host8Rooms {
    tag: Vec<u32>,
    seen: Vec<u16>,
    p: Vec<u16>,
    n: Vec<u8>,
    ord: [u64; H8_ALL],
    cur: [usize; H8_ALL],
    gc_bytes: usize,
    gc_cursor: usize,
    live: usize,
    passes: u64,
    hits: u64,
    allocs: u64,
    evicted: u64,
    refused: u64,
    freed: u64,
    kept: u64,
}

impl Host8Rooms {
    fn new() -> Host8Rooms {
        Host8Rooms {
            tag: vec![0u32; H8_ROOMS],
            seen: vec![0u16; H8_ROOMS],
            p: vec![32768u16; H8_ROOMS * H8_NODES],
            n: vec![0u8; H8_ROOMS * H8_NODES],
            ord: [0; H8_ALL],
            cur: [H8_NONE; H8_ALL],
            gc_bytes: 0,
            gc_cursor: 0,
            live: 0,
            passes: 0,
            hits: 0,
            allocs: 0,
            evicted: 0,
            refused: 0,
            freed: 0,
            kept: 0,
        }
    }

    fn open(&mut self, s: usize, tag: u32) -> usize {
        self.tag[s] = tag;
        self.seen[s] = 1;
        if !H8_INHERIT {
            for i in s * H8_NODES..(s + 1) * H8_NODES {
                self.p[i] = 32768;
                self.n[i] = 0;
            }
        }
        self.allocs += 1;
        s
    }

    // Find the room for an ordinal, or open a stub for it. A room seen at least H8_KEEP times is
    // never evicted to make space; if a bucket holds only such rooms, the new context gets none.
    fn room(&mut self, ordinal: u64) -> usize {
        let vid = (ordinal % H8_VIRTUAL) * H8_STRIDE % H8_VIRTUAL;
        let base = (vid as usize % (H8_ROOMS / H8_BUCKET)) * H8_BUCKET;
        let tag = ((ordinal.wrapping_mul(0x9E37_79B9_7F4A_7C15) >> 40) as u32) | 1;
        let mut empty = H8_NONE;
        let mut weakest = H8_NONE;
        for s in base..base + H8_BUCKET {
            if self.tag[s] == tag {
                self.seen[s] = self.seen[s].saturating_add(1);
                self.hits += 1;
                return s;
            }
            if self.tag[s] == 0 {
                if empty == H8_NONE {
                    empty = s;
                }
            } else if (H8_EVICT_ANY || self.seen[s] < H8_KEEP) && (weakest == H8_NONE || self.seen[s] < self.seen[weakest]) {
                weakest = s;
            }
        }
        if empty != H8_NONE {
            self.live += 1;
            return self.open(empty, tag);
        }
        if weakest != H8_NONE {
            self.evicted += 1;
            return self.open(weakest, tag);
        }
        self.refused += 1;
        H8_NONE
    }

    fn begin(&mut self, ord: [u64; H8_ALL]) {
        self.ord = ord;
        for (l, &o) in ord.iter().enumerate() {
            self.cur[l] = self.room(o);
        }
    }

    fn nibble(&mut self, first: u64) {
        for l in 0..H8_ALL {
            self.cur[l] = self.room(self.ord[l] ^ ((first + 1) << 40));
        }
    }

    #[inline]
    fn slot(&self, l: usize) -> Option<usize> {
        if self.cur[l] == H8_NONE {
            None
        } else {
            Some(self.cur[l])
        }
    }

    // Garbage collection, once every H8_GC_EVERY bytes, over the next slice of the store.
    fn tick(&mut self) {
        self.gc_bytes += 1;
        if self.gc_bytes < H8_GC_EVERY {
            return;
        }
        self.gc_bytes = 0;
        if H8_GC_MODE == 0 || (H8_GC_MODE == 1 && self.live * H8_FULL_DEN <= H8_ROOMS * H8_FULL_NUM) {
            return;
        }
        self.passes += 1;
        for s in self.gc_cursor..self.gc_cursor + H8_GC_SLICE {
            if self.tag[s] == 0 {
                continue;
            }
            if H8_GC_MODE == 1 && self.seen[s] < H8_KEEP {
                self.tag[s] = 0;
                self.seen[s] = 0;
                self.live -= 1;
                self.freed += 1;
            } else {
                self.seen[s] >>= 1;
                self.kept += 1;
            }
        }
        self.gc_cursor = (self.gc_cursor + H8_GC_SLICE) % H8_ROOMS;
    }
}

impl Drop for Host8Rooms {
    fn drop(&mut self) {
        let live = self.tag.iter().filter(|&&t| t != 0).count();
        assert_eq!(live, self.live);
        println!(
            "HOST8_ROOMS|rooms={H8_ROOMS}|live={live}|hits={}|opened={}|evicted={}|refused={}|gc_passes={}|gc_freed={}|gc_kept={}|gc_every={H8_GC_EVERY}|gc_mode={H8_GC_MODE}|gc_div={H8_GC_DIV}|full={H8_FULL_NUM}/{H8_FULL_DEN}|evict_any={H8_EVICT_ANY}|inherit={H8_INHERIT}|keep={H8_KEEP}|lanes={H8_LANES}|deep={H8_DEEP}|order={H8_ORDER}",
            self.hits, self.allocs, self.evicted, self.refused, self.passes, self.freed, self.kept
        );
    }
}
