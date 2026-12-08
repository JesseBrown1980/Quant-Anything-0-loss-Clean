#!/usr/bin/env python3
"""Native IX three-universe intake. Python is integer I/O and orchestration.
All acquired source is data, never executed. Native IX discovers and plays.
One predetermined composition generation; no held-out selection."""
import collections, hashlib, json, pathlib, struct, subprocess, sys
from transfer_learning import sha, read_tar, glyphs, fields
from cross_corpus_generations import parse
from variable_external_learning import bank, expand
P=pathlib.Path
HERE=P(__file__).resolve().parent
BASE=P("base")
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def seal(folder):
    with (folder/"SHA256SUMS").open("w") as f:
        for p in sorted(folder.iterdir()):
            if p.is_file() and p.name!="SHA256SUMS":f.write(digest(p)+"  "+p.name+"\n")
def base():
    p=P("ancestral");c=json.loads((p/"BANKS.json").read_text())
    old=read_tar(p/"BANKS.tar",c["sha256"],c["members"])
    g=old["glyph.bin"];b=old["bank-01.bin"];ix=old["ix"]
    assert sha(b)=="0611921df4b2bdea68f33cb836fc5eacef8be50c51a2e4da877cfabbd4896ee7" and len(ix)==461288
    levels=parse(g,b);assert len(levels)<16 and sum(map(len,levels))<1024
    BASE.mkdir();(BASE/"glyph.bin").write_bytes(g);(BASE/"inherited.bank").write_bytes(b)
    (BASE/"ix").write_bytes(ix);(BASE/"ix").chmod(0o700);seal(BASE)
def sources():
    dirs=sorted(P("sources").glob("asolaria-source-shard-*"))+[P("hub")]
    assert len(dirs)==21
    seen=set(); totals=collections.Counter()
    with P("source-train.bin").open("wb") as train,P("source-hold.bin").open("wb") as hold:
        for d in dirs:
            subprocess.run(["sha256sum","-c","ROOT.sha256"],cwd=d,check=True)
            rows={}
            for line in (d/"coverage.jsonl").open():
                r=json.loads(line)
                if r["status"]!="CAPTURED":continue
                k=r["repo"]+"@"+r["revision"]+"/"+r["path"]
                if r.get("platform")=="huggingface":k="hf/"+r["kind"]+"/"+k
                assert k not in rows;rows[k]=(r["sha256"],r["bytes"])
            with (d/"curriculum.bin").open("rb") as f:
                while magic:=f.read(8):
                    assert magic==b"ASOLALG1"
                    n,m=struct.unpack("<IQ",f.read(12));assert 0<n<65536 and m<=4194304
                    k=f.read(n);b=f.read(m);assert len(b)==m
                    h=sha(b);assert rows.pop(k.decode())==(h,m)
                    totals["frames"]+=1;totals["body_bytes"]+=m
                    if h in seen:continue
                    seen.add(h);tag="hold" if int(h[:8],16)%10==0 else "train"
                    (hold if tag=="hold" else train).write(b)
                    totals[tag+"_bodies"]+=1;totals[tag+"_bytes"]+=m
            assert not rows
    assert totals["frames"]>=33500 and totals["train_bytes"]>0 and totals["hold_bytes"]>0
    print("SOURCE_SPLIT|"+ "|".join(f"{k}={v}" for k,v in sorted(totals.items())),flush=True)
    P("source-hold.sha256").write_text(digest(P("source-hold.bin"))+"  source-hold.bin\n")
def wiki(part):
    manifest=json.loads((HERE/"cipc02_wiki10_manifest.json").read_text())
    row=next(x for x in manifest["parts"] if x["part"]==part)
    for f in ["rooms","stubs"]:
        p=P("input")/(f+".bin");assert p.stat().st_size==int(row[f+"_bytes"]) and digest(p)==row[f+"_sha256"]
    subprocess.run(["work/asolaria_codex","unpack","work/key.raw","2","input/rooms.bin","wiki.raw"],check=True)
    assert P("wiki.raw").stat().st_size==500000000 and digest(P("wiki.raw"))==row["raw_sha256"]
    print(f"WIKI_RESTORE|part={part}|bytes=500000000|sha256={row['raw_sha256']}|exact=1",flush=True)
def discover(path,out):
    g=(BASE/"glyph.bin").read_bytes();b=(BASE/"inherited.bank").read_bytes()
    exp=expand(g,parse(g,b));counts=collections.Counter();tokens=0;length=0;chunks=0
    p=P("discover-block.bin")
    with P(path).open("rb") as f:
        while raw:=f.read(1000000):
            p.write_bytes(raw)
            text=subprocess.check_output([str(BASE/"ix"),"discover-level",str(BASE/"glyph.bin"),str(p),str(BASE/"inherited.bank")],text=True)
            head,*lines=text.splitlines();h=fields(head)
            assert h["source_sha256"]==sha(raw) and h["dict_sha256"]==sha(g) and h["inverse"]=="EXACT"
            assert len(lines)==int(h["pairs"])
            for line in lines:
                a,z,n=map(int,line.split());assert 0<=a<len(exp) and 0<=z<len(exp) and n>0
                counts[a,z]+=n
            tokens+=int(h["tokens"]);length+=len(raw);chunks+=1
            if chunks%50==0:print(f"INTAKE_PROGRESS|chunks={chunks}|bytes={length}",flush=True)
    p.unlink()
    d=P(out);d.mkdir()
    with (d/"counts.bin").open("wb") as f:
        for (a,z),n in sorted(counts.items()):f.write(struct.pack("<HHQ",a,z,n))
    meta={"bytes":length,"tokens":tokens,"chunks":chunks,"source_sha256":digest(P(path)),
          "base_sha256":sha(b),"glyph_sha256":sha(g)}
    (d/"META.json").write_text(json.dumps(meta,sort_keys=True)+"\n");seal(d)
    print("INTAKE|"+ "|".join(f"{k}={v}" for k,v in meta.items()),flush=True)
def merge():
    g=(BASE/"glyph.bin").read_bytes();b=(BASE/"inherited.bank").read_bytes()
    levels=parse(g,b);exp=expand(g,levels)
    def load(d):
        subprocess.run(["sha256sum","-c","SHA256SUMS"],cwd=d,check=True)
        m=json.loads((d/"META.json").read_text())
        assert m["base_sha256"]==sha(b) and m["glyph_sha256"]==sha(g)
        c=collections.Counter()
        for a,z,n in struct.iter_unpack("<HHQ",(d/"counts.bin").read_bytes()):
            assert (a,z) not in c and 0<=a<len(exp) and 0<=z<len(exp) and n>0;c[a,z]=n
        return c,m
    a,am=load(P("counts/source-counts"));w=collections.Counter();wt=wb=0
    for i in range(19):
        c,m=load(P("counts")/f"wiki-counts-{i:02d}")
        assert m["bytes"]==500000000;w.update(c);wt+=m["tokens"];wb+=m["bytes"]
    assert wb==9500000000 and wt>0 and am["tokens"]>0
    joint=collections.Counter({p:a[p]*wt+w[p]*am["tokens"] for p in a.keys()|w.keys()})
    budget=min(128,1024-sum(map(len,levels)))
    d=P("banks");d.mkdir()
    for name,c in [("inherited",None),("asolaria",a),("wiki",w),("joint",joint)]:
        chosen=[];seen=set(exp)
        if c is not None:
            for (x,y),n in sorted(c.items(),key=lambda q:(-q[1],q[0])):
                v=exp[x]+exp[y]
                if n<8 or len(v)>160 or v in seen:continue
                chosen.append((x,y));seen.add(v)
                if len(chosen)==budget:break
        result=bank(g,levels+[chosen]) if chosen else b
        assert parse(g,result)==levels+([chosen] if chosen else [])
        (d/(name+".bank")).write_bytes(result)
        print(f"UNIVERSE_BANK|arm={name}|new_glyphs={len(chosen)}|bank_bytes={len(result)}|sha256={sha(result)}",flush=True)
    seal(d)
    print(f"UNIVERSE_INTAKE|source_train_bytes={am['bytes']}|wiki_train_bytes={wb}|candidate_budget={budget}|joint_equal_domain_weight=1",flush=True)
if __name__=="__main__":
    mode=sys.argv[1]
    if mode=="base":base()
    elif mode=="sources":sources()
    elif mode=="wiki":wiki(sys.argv[2])
    elif mode=="discover":discover(*sys.argv[2:])
    elif mode=="merge":merge()
    else:raise SystemExit("unknown mode")
