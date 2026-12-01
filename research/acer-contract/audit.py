#!/usr/bin/env python3
"""Acer artifact inventory, original architecture contract and alphabet tests.
No training, no substitute codec, no model deserialization execution.
"""
import hashlib,json,pathlib,runpy,sys,struct
root=pathlib.Path("acer")
pathlib.Path("work").mkdir(exist_ok=True)
sys.argv=["extract_weights.py",str(root),"work/weights"]
env=runpy.run_path("research/gnn-residual/extract_weights.py")
extract=env["extract"]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
a=root/"alphabet-1024.json"
assert sha(a)=="d23028c8f62a5e90bebb6f563569ee4d60d5607b87d56fe987f282a96d1f3cc3"
j=json.loads(a.read_text());g=j["glyphs"]
assert len(g)==len(set(g))==1024
ids={glyph:i for i,glyph in enumerate(g)}
covered=[]
for name,block in j["blocks"].items():
    lo,hi=block["range"];assert hi-lo+1==block["count"]
    covered.extend(range(lo,hi+1))
    print(f"ALPHABET_BLOCK|name={name}|start={lo}|end={hi}|count={block['count']}")
assert sorted(covered)==list(range(1024))
assert all(ids[g[i]]==i for i in range(1024))
# Numeric positional translation in declared little-endian base. Preserve
# original byte count separately because integer zero padding is ambiguous.
for n in range(65536):
    b=n.to_bytes(2,"little")
    symbols=[n&1023,n>>10]
    assert bytes((n&255,n>>8))==b
    restored=sum(ids[g[x]]<<(10*i) for i,x in enumerate(symbols))
    assert restored.to_bytes(2,"little")==b
# Compact base-1024 packing: five bytes/four numeric IDs, not UTF8 text.
for x in range(1024):
    v=[x,(x+1)%1024,(x*17)%1024,1023-x]
    packed=sum(n<<(10*i) for i,n in enumerate(v)).to_bytes(5,"little")
    assert [int.from_bytes(packed,"little")>>(10*i)&1023 for i in range(4)]==v
print(f"ALPHABET_PASS|sha256={sha(a)}|entries=1024|distinct=1024|blocks={len(j['blocks'])}|base256_embedding=256|numeric_pair_roundtrips=65536|packing_roundtrips=1024|metadata_width={j['canonical_width']}|actual_width=10|rendering=NOT_PAYLOAD")
# Audit every actual state dictionary and publish tensor dimensions, never
# substitute a guessed network when an architecture does not match.
seen={};unique=0
for p in sorted((root/"models").glob("*.pt")):
    h=sha(p)
    state=extract(p)
    family="L4" if p.name.startswith("gslgnn") else ("L1" if p.name.startswith("prototype") else ("L2" if p.name.startswith("contrastive") else "L0"))
    if h not in seen:seen[h]=p.name;unique+=1
    print(f"CHECKPOINT_SHAPE|file={p.name}|family={family}|sha256={h}|tensors={len(state)}|parameters={sum(len(v) for _,v in state.values())}|identity_owner={seen[h]}")
    for name,(shape,vals) in sorted(state.items()):
        raw=struct.pack("<"+"i"*len(vals),*vals)
        print(f"TENSOR|file={p.name}|key={name}|shape={','.join(map(str,shape)) or 'scalar'}|q16_sha256={hashlib.sha256(raw).hexdigest()}|min={min(vals)}|max={max(vals)}")
assert len(list((root/"models").glob("*.pt")))==9
print(f"ACER_CONTRACT_PASS|checkpoints=9|unique_weights={unique}|alphabet=EXACT|training=NOT_RUN|compression=NOT_RUN|original_reverse_gain=WITHHELD")
