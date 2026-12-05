"""Prepare the 48 published, hash-pinned GGUF bodies as one byte corpus.

No tensor arithmetic, no model weight averaging and no claim that a GGUF is
an executable function. The raw body and boundary manifest are reversible.
"""
import hashlib,json,pathlib,shutil,subprocess
P=pathlib.Path
FRAME=65520
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def prepare(w,out):
    manifest=json.loads(P(__file__).with_name("cipc02_gguf_manifest.json").read_text())
    rows=manifest["files"]
    assert len(rows)==48 and len({r["sha256"] for r in rows})==48
    assert sum(r["bytes"] for r in rows)==1037169360
    root=w/"gguf-sources";root.mkdir()
    offsets={"all":0,"train":0,"test":0,"excluded":0}
    records=[]
    with (w/"a-all.bin").open("wb") as full,(w/"a-train.bin").open("wb") as tr,(w/"a-test.bin").open("wb") as te:
        for r in rows:
            name=r["name"];assert P(name).name==name and name.endswith(".gguf")
            path=root/name
            subprocess.run(["curl","--fail","--location","--retry","4","--silent","--show-error",r["url"],"-o",str(path)],check=True)
            assert path.stat().st_size==r["bytes"] and sha(path)==r["sha256"]
            with path.open("rb") as f:assert f.read(4)==b"GGUF"
            # Fable-family holdout; exclude explicitly Wikipedia-derived body
            # from the held-out comparison, include it in the full freeze.
            up=name.upper()
            split="excluded" if "WIKIPEDIA" in up else ("test" if "FABLE" in up else "train")
            rec=dict(r,split=split,all_offset=offsets["all"],split_offset=offsets[split])
            records.append(rec)
            with path.open("rb") as f:shutil.copyfileobj(f,full,4*1024*1024)
            if split!="excluded":
                with path.open("rb") as f:shutil.copyfileobj(f,te if split=="test" else tr,4*1024*1024)
            offsets["all"]+=r["bytes"];offsets[split]+=r["bytes"]
            print("GGUF_INPUT|"+json.dumps(rec,sort_keys=True),flush=True)
    assert offsets["all"]==1037169360 and offsets["train"]>0 and offsets["test"]>0
    # Verify reversible source boundaries from the actual combined body.
    with (w/"a-all.bin").open("rb") as f:
        for r in records:
            assert f.tell()==r["all_offset"]
            h=hashlib.sha256();left=r["bytes"]
            while left:
                b=f.read(min(left,4*1024*1024));assert b;h.update(b);left-=len(b)
            assert h.hexdigest()==r["sha256"]
        assert not f.read(1)
    # Deterministic stratified eight-frame pilot, drawing from different
    # source GGUFs where possible; do not use held-out bytes for training.
    for split in ("train","test"):
        eligible=[r for r in records if r["split"]==split and r["bytes"]>=FRAME]
        assert eligible
        with (w/("a-"+split+"-sample.bin")).open("wb") as f:
            for i in range(8):
                r=eligible[i%len(eligible)]
                offset=(r["bytes"]-FRAME)*(i+1)//9
                with (root/r["name"]).open("rb") as g:
                    g.seek(offset);b=g.read(FRAME);assert len(b)==FRAME;f.write(b)
    result={"scope":"PUBLISHED_48_GGUF_MANIFEST","source":manifest["source"],"files":records,
            "bytes":offsets,"full_sha256":sha(w/"a-all.bin"),"train_sha256":sha(w/"a-train.bin"),
            "test_sha256":sha(w/"a-test.bin"),"exact_individual_reconstruction":True,
            "holdout_policy":"Fable-named bodies; known Wikipedia hybrid excluded from holdout-safe arms only",
            "related_artifact_overlap_not_ruled_out":True}
    (out/"ASOLARIA-MANIFEST.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    shutil.rmtree(root)
