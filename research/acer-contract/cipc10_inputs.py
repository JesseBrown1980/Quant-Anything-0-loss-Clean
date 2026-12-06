#!/usr/bin/env python3
"""Authenticate every pinned entry, retain distinct participant IDs.
The source is split into four disjoint byte regions before sampling.
Training repeats within a region only when a body is smaller than 8 frames.
"""
import hashlib,json,pathlib,subprocess,collections
P=pathlib.Path
F=65520
I=P("participant-input");I.mkdir()
inv=json.loads(P("expanded-inventory/HF-GGUF-INVENTORY.json").read_text())
rows=inv["files"]
assert len(rows)==142 and sum(r["bytes"] for r in rows)==5056270056
assert len({(r["type"],r["repo"],r["revision"],r["path"]) for r in rows})==142
# Select a pair of duplicate entries and two distinct other identities.
# Pin the selection from metadata alone, before examining samples.
eligible=[(i,r) for i,r in enumerate(rows) if r["bytes"]>=32*F and r["lfs_sha256"] and r["status"]!="gated"]
groups=collections.defaultdict(list)
for i,r in eligible:groups[r["lfs_sha256"]].append((i,r))
pair=min((v for v in groups.values() if len(v)>=2),key=lambda v:(v[0][1]["bytes"],v[0][0]))
other=sorted((v[0] for k,v in groups.items() if k!=pair[0][1]["lfs_sha256"]),key=lambda v:(v[1]["bytes"],v[0]))[:2]
selected=pair[:2]+other
assert len(selected)==4
rows=[dict(r,inventory_id=i) for i,r in selected]
records=[]
for i,r in enumerate(rows):
    assert r["status"]!="gated"
    p=I/"body.gguf"
    subprocess.run(["curl","--fail","--location","--retry","4","--silent","--show-error",r["url"],"-o",str(p)],check=True)
    assert p.stat().st_size==r["bytes"]
    h=hashlib.sha256();git=hashlib.sha1();git.update(("blob "+str(r["bytes"])+"\0").encode())
    with p.open("rb") as f:
        assert f.read(4)==b"GGUF";f.seek(0)
        while b:=f.read(4*1024*1024):h.update(b);git.update(b)
    digest=h.hexdigest()
    if r["lfs_sha256"]:assert digest==r["lfs_sha256"]
    else:assert git.hexdigest()==r["git_blob"]
    rec={"id":i,"inventory_id":r["inventory_id"],"repo":r["repo"],"revision":r["revision"],"path":r["path"],"source_bytes":r["bytes"],"source_sha256":digest,"samples":{}}
    bounds=[r["bytes"]*j//4 for j in range(5)]
    with p.open("rb") as f:
        for j,(name,want) in enumerate((("g1",8*F),("validation",F),("g2",8*F),("test",F))):
            lo,hi=bounds[j:j+2]
            n=min(want,hi-lo);assert n>0
            # Distinct repo entries may experience different offsets even
            # when they share the same underlying bytes.
            offset=lo+(hi-lo-n)*(i%97)//96
            f.seek(offset);b=f.read(n);assert len(b)==n
            repeats=name in ("g1","g2") and n<want
            if repeats:b=(b*((want+n-1)//n))[:want]
            dst=I/f"{i:03}-{name}.bin";dst.write_bytes(b)
            rec["samples"][name]={"offset":offset,"source_sample_bytes":n,"bytes":len(b),"repeated":repeats,"sha256":hashlib.sha256(b).hexdigest()}
    p.unlink();records.append(rec)
    print("PARTICIPANT_INPUT|"+json.dumps(rec,sort_keys=True),flush=True)
(I/"INPUT.json").write_text(json.dumps({"scope":"FOUR_WARM_PILOT_PARTICIPANTS","participants":records,"related_file_overlap_not_ruled_out":True},sort_keys=True,indent=2)+"\n")
