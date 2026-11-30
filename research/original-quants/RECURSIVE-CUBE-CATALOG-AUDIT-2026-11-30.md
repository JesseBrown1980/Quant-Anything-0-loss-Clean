# Recursive cube replay and original catalog audit — 2026-11-30

Status: synthetic integer replay PASS, historical source recovery partial. No arbitrary file compression claim. No historical source changes. No original April service execution.

## Source anchors
Asolaria dev commit b29aa1fa4490d38ff3511a2de8975ec3a7ebffc2:
- tools/build-compact-agent-index-catalogs.js 1d759f9b49307d75036a85deef5da36eb520197f: compact rows ID/name/tags/chain, caps tags at five and chain at four, page router and chunks. Referential index, not invertible source document compression.
- tools/brown-hilbert-human-pid-mint.js f246762b25f790b44321588ad588db3c7a337f4e: prime cube p^3; residue=slot mod p; turn=floor(slot/p); slot=p*turn+residue exactly. BH256 label uses first 64 SHA-256 bits, not a reversible 256-bit encoding.
- tools/hilbert-omni-35D.json 43238a6342514e543408d655e97784a5fa88e73b
- tools/hilbert-omni-47D.json 6244eb1124957ed1a74d7ca880b8df39edfbe711
- src/hg256RuntimeContract.js 7cc4a3d889214288d41ef8cc728ad9721cb5469d: stable hashes, transport maps and envelopes; no direct numerical Quant engine established.
- tools/cube/hilbert-intersection-engine.js 490da269689a842a829dd8b631f1079220752681: inherited original classification law.
- April 9 operating record reports LX-477 four-way invariant, 9151 to 16967 observations; original full observation snapshots and omnishannon-reflect-2592.js not recovered; not rerun.
- April lens registry's D26/D30/D32 semantics differ from 35D/47D named schema; 47D puts boundary evidence in D47. Preserve schema version, do not identify dimensions by integer alone.

Independent integer census of original JSON registries: 47/47 prime cubes correct; first 35 names and cube values match across the two registries. Sums D1..24=3783777, D1..35=23643842, D1..47=95864524. Published totals are 3683696, 23543761, 95764443 respectively, each short by 100081. Added D25..35 sum 19860065 and D36..47 sum 72220682 correct. Full product bit lengths 570 (35D), 840 (47D); finite for fixed schema. Sum and product are different quantities.

## Combined Quant source
Quant-anything-0-loss commit b93c03bce3da9ad194842f8a0d5577c576aa22de:
- programs/tuple-engine-june/combined-quant-engine.mjs ab95ca6af24b4d4afb6781957dbd4ef61fe353e8
- programs/tuple-engine-june/proofs/combined-quant-DIRECT-VERIFY.hbp 6f2b1cd7709212edafe398566b5c4918c456bbbe
- programs/tuple-engine-june/proofs/combined-quant-engine.hbp 80332959a6e0c0b20742607859b250aa1abcf895
June 15 source directly imports seven shipped modules and makes 113 sectors, 500 rooms/shard, glyph=room mod 1024, binder prime-power lanes. Fixed tuple is 1024 turbo +128 signs +1024 zeta +1024 histogram=3200 bytes; scale and von Mangoldt accumulator returned separately. Historical 12/12 tests are not fresh verification; SHA proves integrity with retained input, does not reconstruct discarded input. May HYP-256/257 fast-packet source remains unrecovered despite alternate branch tree checks.

## New conditional recursive experiment CR01
Three levels, 1+6+36=43 maps/tree. Root stores all 18 presence bits; each child inherits two six-bit axes and replaces axis j mod 3 with a paid six-bit value in one byte. Fixed axis order and classification law. No fitting or hidden leaf data. Each tree packet: 4-byte magic +3-byte root +42 child bytes =49. Explicit baseline: 43*324=13932 packed map bytes. 32 trees: 1376 maps, 1783296 states, 445824 explicit bytes versus 1568 packet bytes; ratio 13932/49 =284.3265:1. Independent direct loop and set-mask playback agreed. 160 malformed packet tests rejected (not arbitrary valid-packet corruption detection). No digest stored in packet; SHA below is test receipt, not wire authentication.
Test corpus generator seed 20261130. Receipt SHA256 f224cd038a41bd8e07d0c9c20e149942639c3982a2d9999167faa399cc6abc30. Original 294-case test reran and matched 44b49415f8d545d1e36fe90aca1a69ffd90bea504576f60d2eb72b4d71b761f4.
Full experimental Python harness on local runner was 3318 bytes (includes test generator and oracle as well as decoder), paid once yields 4886 bytes, ~91.24:1; excludes shared interpreter/runtime, no claim of self-contained executable. This is a new conditional model not an original Quant or universal codec. Native Rust unavailable locally; no hosted run submitted in this turn.

## Reproduction (Python integer oracle)
```python
from itertools import product
from hashlib import sha256
from random import Random
N=1296; MASK=(1<<18)-1
coords=list(product(range(6),repeat=4))
def direct(l,p,s,d,L,P,S):
    if (l==0 and p==0 and s==3) or (d==5 and p==1 and not P[p]): return 3
    if L[l] and P[p] and S[s]: return 0
    if (l==3 and s==0) or (p==1 and l==2) or (s==3 and p==4): return 2
    return 1
fs={i for i,(l,p,s,d) in enumerate(coords) if (l,p,s)==(0,0,3)}
fd={i for i,(l,p,s,d) in enumerate(coords) if d==5 and p==1}
ex={i for i,(l,p,s,d) in enumerate(coords) if (l==3 and s==0) or (p==1 and l==2) or (s==3 and p==4)}
masks=[[{i for i,c in enumerate(coords) if c[a]==v} for v in range(6)] for a in range(3)]
def inputs(v): return tuple([bool(v&(1<<(k+j))) for j in range(6)] for k in (0,6,12))
def play(v):
    L,P,S=inputs(v)
    f=fs | (fd if not P[1] else set())
    a=set.intersection(*(set().union(*(m for m,b in zip(ms,vs) if b)) for ms,vs in zip(masks,(L,P,S))))-f
    c=ex-a-f
    out=bytearray([1]*1296)
    for state,indices in [(0,a),(2,c),(3,f)]:
        for i in indices: out[i]=state
    return bytes(out)
def packed(a): return bytes(sum(a[i+j]<<(2*j) for j in range(4)) for i in range(0,len(a),4))
def freeze(root,children):
    assert len(children)==42 and all(0<=x<64 for x in children) and 0<=root<=MASK
    return b'CR01'+root.to_bytes(3,'big')+bytes(children)
def decode(b):
    if len(b)!=49 or b[:4]!=b'CR01':raise ValueError('frame')
    root=int.from_bytes(b[4:7],'big'); vals=b[7:]
    if root>MASK or any(v>=64 for v in vals):raise ValueError('range')
    nodes=[root]; k=0
    for parent in range(7):
        for j in range(6):
            shift=(j%3)*6;nodes.append((nodes[parent]&~(63<<shift))|(vals[k]<<shift));k+=1
    return b''.join(packed(play(n)) for n in nodes)
def truth(root,children):
    nodes=[inputs(root)]; k=0
    for parent in range(7):
        for j in range(6):
            a=[list(v) for v in nodes[parent]];a[j%3]=[bool(children[k]&(1<<i)) for i in range(6)];nodes.append(a);k+=1
    return b''.join(packed(bytes(direct(*c,*a) for c in coords)) for a in nodes)
rng=Random(20261130); h=sha256();total=0
for i in range(32):
    root=rng.randrange(1<<18);children=[rng.randrange(64) for _ in range(42)];b=freeze(root,children);a=decode(b);assert a==truth(root,children);h.update(b+a);total+=len(a)
    for bad in (b[:-1],b+b'\0',b'XX'+b[2:],b[:4]+b'\xff'+b[5:],b[:7]+b'\x40'+b[8:]):
        try:decode(bad)
        except ValueError:pass
        else:raise AssertionError('bad accepted')
assert total==445824
assert h.hexdigest()=='f224cd038a41bd8e07d0c9c20e149942639c3982a2d9999167faa399cc6abc30'
print('PASS',total,h.hexdigest())
```
Next: native Rust independent oracle, paid authentication and fallback for non-generated maps; original fast packet and LX-477 snapshot recovery remain open.
