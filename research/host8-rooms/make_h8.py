#!/usr/bin/env python3
"""Derive work/crown-disk-h8.rs from the pinned control source work/crown-disk.rs.

Adds the Host 8 stubbed-room model as H8_LANES extra mixer inputs. Every other model, mixer,
SSE stage and coder line is unchanged, so the control (omega70) and the room arm (omega70h8)
differ only by the rooms. Each replacement must match exactly once.
"""
import sys
from pathlib import Path

DEEP = len(sys.argv) > 1 and sys.argv[1] == "deep"

src = Path("work/crown-disk.rs").read_text()
rooms = Path("research/host8-rooms/host8_rooms.rs").read_text()
if DEEP:
    import os
    deep = int(os.environ.get("H8_DEEP_ORDERS", "9")); bits = int(os.environ.get("H8_STORE_BITS", "25"))
    for a, b in [("const H8_BITS: u32 = 22;", f"const H8_BITS: u32 = {bits};"), ("const H8_DEEP: usize = 0;", f"const H8_DEEP: usize = {deep};"),
                 ("const H8_TABLE_ORDERS: usize = 10;", f"const H8_TABLE_ORDERS: usize = {10 - deep};")]:
        assert rooms.count(a) == 1, a
        rooms = rooms.replace(a, b)

changes = [
    # table orders above H8_TABLE_ORDERS are not allocated (deep mode moves them into rooms)
    ("t: (0..k).map(|_| vec![32768u16; TSIZE]).collect(),", "t: (0..k).map(|o| vec![32768u16; if o < H8_TABLE_ORDERS { TSIZE } else { 1 }]).collect(),"),
    ("tn: (0..k).map(|_| vec![0u8; TSIZE]).collect(),", "tn: (0..k).map(|o| vec![0u8; if o < H8_TABLE_ORDERS { TSIZE } else { 1 }]).collect(),"),
    ("        for o in 1..=k {\n            let idx = ((self.ctx_h[o]", "        assert_eq!(k, H8_TABLE_ORDERS + H8_DEEP);\n        for o in 1..=k.min(H8_TABLE_ORDERS) {\n            let idx = ((self.ctx_h[o]"),
    ("        for o in 1..=k {\n            let idx = self.idxs[o - 1]; let nn = self.tn[o - 1][idx] as usize;", "        for o in 1..=k.min(H8_TABLE_ORDERS) {\n            let idx = self.idxs[o - 1]; let nn = self.tn[o - 1][idx] as usize;"),
    # one mixer input per room lane
    ("let nin = k + 4 + 1;", "let nin = k + 4 + 1 + H8_INPUTS;"),
    # model fields
    ("    bucket_base: usize, wctx1: u64, wctx2: u64,\n}",
     "    bucket_base: usize, wctx1: u64, wctx2: u64,\n    h8: Host8Rooms, h8_ppwh: u64, h8_node: usize,\n}"),
    ("            bucket_base: 0, wctx1: 0, wctx2: 0,\n        }",
     "            bucket_base: 0, wctx1: 0, wctx2: 0,\n            h8: Host8Rooms::new(), h8_ppwh: 0, h8_node: 0,\n        }"),
    # byte start: lane ordinals from decoded history only, then the first-nibble rooms
    ("        self.wctx2 = (self.wh.wrapping_mul(0x01000193) ^ self.pwh.wrapping_mul(0x9E3779B1)) & 0xFFFFFFFF;\n    }",
     "        self.wctx2 = (self.wh.wrapping_mul(0x01000193) ^ self.pwh.wrapping_mul(0x9E3779B1)) & 0xFFFFFFFF;\n"
     "        let r = self.hist.recent();\n"
     "        let mut o12: u64 = 0;\n"
     "        if r.len() >= H8_ORDER { for &g in &r[r.len() - H8_ORDER..] { o12 = o12.wrapping_mul(0x9E3779B1).wrapping_add(g as u64 + 1) & 0xFFFF_FFFF; } }\n"
     "        let words = (self.wh ^ self.pwh.wrapping_mul(0x2545_F491) ^ self.h8_ppwh.wrapping_mul(0x9E37_79B1)) & 0xFFFF_FFFF;\n"
     "        let mut ord = [0u64; H8_ALL]; ord[0] = o12 | (1u64 << 32); ord[1] = words | (2u64 << 32);\n"
     "        for o in H8_TABLE_ORDERS + 1..=self.k { ord[H8_LANES + o - 1 - H8_TABLE_ORDERS] = self.ctx_h[o] | ((10 + o as u64) << 32); }\n"
     "        self.h8.begin(ord);\n"
     "    }"),
    # per bit: second-nibble rooms at bit 4, then room inputs into the mixer
    ("        // fixed-point mixer\n",
     "        if j == 4 { self.h8.nibble((c & 15) as u64); }\n"
     "        self.h8_node = if j < 4 { c } else { (1usize << (j - 4)) | (c & ((1usize << (j - 4)) - 1)) };\n"
     "        for l in 0..H8_LANES {\n"
     "            let (mature, young) = match self.h8.slot(l) { Some(s) => { let i = s * H8_NODES + self.h8_node; let v = self.tb.stretch(self.h8.p[i] as i32); if self.h8.n[i] as u16 >= H8_KEEP { (v, 0) } else { (0, v) } }, None => (0, 0) };\n"
     "            self.st[k + 5 + 2 * l] = mature; self.st[k + 6 + 2 * l] = young;\n"
     "        }\n"
     "        for o in H8_TABLE_ORDERS + 1..=k {\n"
     "            self.st[o - 1] = match self.h8.slot(H8_LANES + o - 1 - H8_TABLE_ORDERS) { Some(s) => self.tb.stretch(self.h8.p[s * H8_NODES + self.h8_node] as i32), None => 0 };\n"
     "        }\n"
     "        // fixed-point mixer\n"),
    # per bit: room update with the engine's own count-adaptive rate
    ("        let g = bit << 16;\n        let (b1, w1, _) = self.a1;",
     "        for l in 0..H8_ALL {\n"
     "            if let Some(s) = self.h8.slot(l) {\n"
     "                let i = s * H8_NODES + self.h8_node; let nn = self.h8.n[i] as usize; let v = self.h8.p[i] as i32;\n"
     "                self.h8.p[i] = (v + ((((bit << 16) - v) * self.rate[nn]) >> 16)).clamp(1, 65534) as u16;\n"
     "                if nn < 255 { self.h8.n[i] = (nn + 1) as u8; }\n"
     "            }\n"
     "        }\n"
     "        let g = bit << 16;\n        let (b1, w1, _) = self.a1;"),
    # third word for lane 1; pwh behaviour itself unchanged
    ("} else { if self.wh != 0 { self.pwh = self.wh; } self.wh = 0; }",
     "} else { if self.wh != 0 { self.h8_ppwh = self.pwh; self.pwh = self.wh; } self.wh = 0; }"),
    # per byte: garbage-collection clock
    ("            self.mpos.insert(key, n);\n        }\n    }",
     "            self.mpos.insert(key, n);\n        }\n        self.h8.tick();\n    }"),
]
changes += [
    # Mixer C (H8_MIXC): fields, allocation, profile selection, dot product and update; inert when H8_MIXC is false
    ("    h8: Host8Rooms, h8_ppwh: u64, h8_node: usize,\n}", "    h8: Host8Rooms, h8_ppwh: u64, h8_node: usize,\n    wc: Vec<i32>, wrowc: usize,\n}"),
    ("            h8: Host8Rooms::new(), h8_ppwh: 0, h8_node: 0,\n        }", "            h8: Host8Rooms::new(), h8_ppwh: 0, h8_node: 0,\n            wc: vec![0i32; if H8_MIXC { b as usize * H8_MIXC_PROF * nin } else { 0 }], wrowc: 0,\n        }"),
    ("        // fixed-point mixer\n",
     "        if H8_MIXC {\n"
     "            let mut top = 0usize;\n"
     "            for o in 1..=k {\n"
     "                let nn = if o <= H8_TABLE_ORDERS { self.tn[o - 1][self.idxs[o - 1]] } else { match self.h8.slot(H8_LANES + o - 1 - H8_TABLE_ORDERS) { Some(s) => self.h8.n[s * H8_NODES + self.h8_node], None => 0 } };\n"
     "                if nn >= 2 { top = o; }\n"
     "            }\n"
     "            let mb = std::cmp::min(self.match_len, 15) / 4;\n"
     "            self.wrowc = (j as usize * H8_MIXC_PROF + top * 4 + mb) * self.nin;\n"
     "        }\n"
     "        // fixed-point mixer\n"),
    ("        let d = (dot >> 19) as i32;",
     "        if H8_MIXC { for i in 0..self.nin { dot += 2 * self.wc[self.wrowc + i] as i64 * self.st[i] as i64; } }\n        let d = (dot >> 19) as i32;"),
    ("            self.w2[self.wrow2b + i] += (self.st[i] * err) >> 15;\n        }\n",
     "            self.w2[self.wrow2b + i] += (self.st[i] * err) >> 15;\n        }\n        if H8_MIXC { for i in 0..self.nin { self.wc[self.wrowc + i] += (self.st[i] * err) >> H8_MIXC_SHIFT; } }\n"),
]
for old, new in changes:
    assert src.count(old) == 1, old
    src = src.replace(old, new)
# Experiment overrides: H8_SET="NAME=VALUE,..." rewrites `const NAME: T = ...;` in the room code;
# H8_TBITS rewrites the engine table size (scaled-pressure tests only).
import os, re
for kv in filter(None, os.environ.get("H8_SET", "").split(",")):
    k, v = kv.split("=", 1)
    rooms, n = re.subn(r"^const %s: ([^=]+) = [^;]+;" % re.escape(k), lambda mm: "const %s: %s = %s;" % (k, mm.group(1).strip(), v), rooms, flags=re.M)
    assert n == 1, k
if os.environ.get("H8_TBITS"):
    src, n = re.subn(r"^const TBITS: u32 = \d+;", "const TBITS: u32 = %s;" % os.environ["H8_TBITS"], src, flags=re.M)
    assert n == 1
out = "work/crown-disk-h8deep.rs" if DEEP else "work/crown-disk-h8.rs"
Path(out).write_text(src + "\n" + rooms)
print("HOST8_SOURCE|replacements=%d|bytes=%d" % (len(changes), len(src) + 1 + len(rooms)))
