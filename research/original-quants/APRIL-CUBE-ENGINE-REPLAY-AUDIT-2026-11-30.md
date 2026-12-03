# April cube engine and conditional coordinate replay audit — 2026-11-30

Original owner: JesseBrown1980/Asolaria, dev commit b29aa1fa4490d38ff3511a2de8975ec3a7ebffc2. Historical source inspected read-only; no live engine, Node process, repair command, or device mutation executed.

## Source pins (Git blob IDs)
- tools/cube/cube-builder.js 72719660630fcf67d4ae7193206ded3182ed314a
- tools/cube/hilbert-intersection-engine.js 490da269689a842a829dd8b631f1079220752681
- tools/cube/cube-self-healer.js 45465bf4633a4b4d40529174f658bf5fd88ef6d1
- tools/cube/cube-orchestrator.js 67b9e8625639e730b1f2ad9e2f9d2c7a1b18f1af
- tools/cube/cube-full-cycle.js b199535f4b463e25081d03d9d18f9ed72371a91d
- tools/cube/omni-shannon.js e6aff9f21b15904409167a86f3025e2e42768097
- tools/cube/omni-shannon-v4-real.js de31779b25fa8d73f88fd79166c951c07cb5b95a
- tools/cube/omni-shannon-v5-deep-cascade.js c1db497b9a5e64fe34fea4aff5dc7af87eca7148
- src/ixFabricAtlasStore.js ce612f7c8a0721612f7cf0d98b621d3b182b4cfa
- brown-hilbert/03-operating-model.md e7195b683f88a4e8c1b6ce28e896ab8363a71a56
- brown-hilbert/05-2026-04-09-landing.md d8eea9372a2819c8b45970dbdaafbd3897957b67
- reports/cube-analysis/federation-self-tensor-collapse-2026-04-07.md a2e9543647df75ec4056a29f8a1c1c3106116f4a

## Verified call chain and limits
Builder materializes roster manifest and seed finding, using supplied dimension/cube labels; no Quant call in this builder. Full cycle invokes coordinate engine, v4 self-diagnosis and live scan, self-healer, then coordinate revalidation. Orchestrator separately reads axis and agent cubes. Atlas source labels crosswalk/controller surfaces map_map_mapped and agent-guide/self-build surfaces cube_cube_cubed; these labels do not establish a numerical Quant implementation. April 9 landing reports LX-477 invariant across four cascades (9151->16967 observations), not independently rerun. Operating model describes Shannon as uncertainty removed per unit effort, not a byte codec.

Coordinate engine enumerates 6 layers x 6 protocols x 6 surfaces x 6 dimensions. It evaluates fixed ordered rules. The 18 Boolean inputs are layer/protocol/surface presence; some are hardcoded and most check file presence, not demonstrated live service. The coordinate labels are categorical tuples, not a demonstrated Hilbert-curve algorithm. Exact playback below is for the statuses ONLY, not arbitrary original files, timestamps, findings, or the original 47-signal research ledger. All eighteen-bit inputs are admitted in the synthetic oracle, including states impossible in the historical readLivePresence implementation. Original Quant call chain still HOLD.

## Conditional exact replay
Fixed bank = axis order and original rule predicates. Input = 18 bits (3 bytes canonical big endian). Status map = 1296*2 bits = 324 bytes; conditional ratio 108:1, excludes fixed rules and framing; cannot claim arbitrary map compression. Four outcomes encode 0 ACTIVE, 1 LATENT, 2 COLLAPSED, 3 FORBIDDEN. Checked 294 synthetic configurations, 381024 cells, zero disagreements, independent integer Python oracle, not native Rust nor a historical run. No full archive rate claimed.

Reproduction:
```python
from itertools import product
from hashlib import sha256
def direct(l,p,s,d,L,P,S):
    if (l==0 and p==0 and s==3) or (d==5 and p==1 and not P[p]): return 3
    if L[l] and P[p] and S[s]: return 0
    if (l==3 and s==0) or (p==1 and l==2) or (s==3 and p==4): return 2
    return 1
coords=list(product(range(6),repeat=4))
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
cases=[0,(1<<18)-1]+[1<<i for i in range(18)]+[((1<<18)-1)^(1<<i) for i in range(18)]+[int.from_bytes(sha256(str(i).encode()).digest()[:3],'big')&((1<<18)-1) for i in range(256)]
h=sha256()
for v in cases:
    packet=v.to_bytes(3,'big')
    truth=bytes(direct(*c,*inputs(v)) for c in coords)
    assert play(int.from_bytes(packet,'big'))==truth
    h.update(packet+truth)
assert h.hexdigest()=='44b49415f8d545d1e36fe90aca1a69ffd90bea504576f60d2eb72b4d71b761f4'
print('PASS',len(cases),len(cases)*1296,h.hexdigest())
```

## Additional source-level defects/limits
- Original external report 1296 nominal beats versus 6*6*6*12=2592; not the same lattice as the coordinate engine's valid 6^4=1296.
- Historical self-report gives 46656 nominal beats ->47 retained, but contains a conflicting 7776 line and no complete machine ledger recovered. No independent reproduction.
- v4 and v5 score weighted additive averages, not multilinear tensor products. Per-dimension mean is separable exactly; original floating arithmetic and rounding not proven bitwise identical. Immune halt must remain a separate OR gate. v5 averages padded waves and repeats some dimensions; no silent deduplication.
- Builder uses nested cube_alignment; orchestrator reads top-level cube/primary_cube and dim/primary_dim for agent summaries, so builder-produced labels can read null. Orchestrator's legacy reference/skill/tool axis values differ from lens registry. Preserve historical versions rather than silently reconcile.
- Healer reports attempted actions, including dry-run WOULD FIX, as healed; no assumption that a report is proof of physical success. Full cycle rechecks coordinate states but not arbitrary external truth.
- Original Quant engines predate later reconstructions per operator; no direct Quant import found in these April cube modules. Next recover source behind original atlas and May quant promotion/packet implementation, keeping exact and inferred lineage separate.

No historical sources modified, no replacement compressor, no new corpus benchmark.
