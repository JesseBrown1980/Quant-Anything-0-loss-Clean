#!/usr/bin/env python3
"""Offline frozen-catalog discovery: same full corpus for discovery and
compression; no claim of held-out generalization. Original neural/Quant8
ranks are unchanged. All candidates and decoder bytes are charged.
"""
import sys, hashlib
from pathlib import Path
sys.path.insert(0,str(Path("research/acer-contract").resolve()))
from shared_recursive_ranking import Ranker
rows=[];exp={};seen=set()
for line in Path("receipts/CENSUS.txt").read_text().splitlines():
    a,b,n,x,y=line.split();a,b,n=map(int,(a,b,n));x,y=bytes.fromhex(x),bytes.fromhex(y)
    assert exp.setdefault(a,x)==x and exp.setdefault(b,y)==y
    if x+y in seen:continue
    seen.add(x+y);rows.append(((a,b),n))
assert 4<=len(rows)<=81 and rows==sorted(rows,key=lambda r:(-r[1],r[0]))
values=[exp.get(i,b"") for i in range(max(exp)+1)]
bank=Path("root/g2.bank").read_bytes()
assert hashlib.sha256(bank).hexdigest()=="0e939bbf71b9c72b22a387e730b847913acc8b72323c5078170b8be28aa073e3"
depth=int.from_bytes(bank[40:42],"little");assert depth==16
end=42+2*depth
counts=[int.from_bytes(bank[i:i+2],"little") for i in range(42,end,2)]
bound=1024+sum(counts[:-1]);assert len(bank)==end+4*sum(counts)
assert counts[-1]+4<=512
ranker=Ranker(True)
for arm in ("baseline","frequency","hybrid"):
    chosen=[] if arm=="baseline" else ranker.select("frequency" if arm=="frequency" else "hybrid_anchor",rows,values,4)[0]
    assert len(chosen)==(0 if arm=="baseline" else 4)
    b=bytearray(bank);b[end-2:end]=(counts[-1]+len(chosen)).to_bytes(2,"little")
    for (a,z),n in chosen:
        assert a<bound and z<bound and n>=8
        b.extend(a.to_bytes(2,"little")+z.to_bytes(2,"little"))
    dest=Path("result-"+arm);dest.mkdir()
    (dest/"g2.bank").write_bytes(b)
    print("NEURAL_GLYPH_ADMIT|arm=%s|candidate_pairs=%s|original_ids=1040|new_ids=%d|bank_bytes=%d|bank_sha256=%s|full_corpus_discovery=1|heldout=0|json=0"%(arm,",".join("%d:%d"%(a,z) for (a,z),_ in chosen),len(chosen),len(b),hashlib.sha256(b).hexdigest()),flush=True)
print("NEURAL_GLYPH_RANK|neural_requested=%d|neural_computed=%d|quant_requested=%d|quant_computed=%d|weights_unchanged=1|json=0"%tuple(ranker.stats[k] for k in ("neural_requested","neural_computed","quant_requested","quant_computed")),flush=True)
