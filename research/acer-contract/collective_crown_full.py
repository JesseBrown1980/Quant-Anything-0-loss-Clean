#!/usr/bin/env python3
"""Construction only. Reuse CIPC16 frozen playback tools without training."""
import hashlib,json,lzma,os,pathlib,shutil,struct,subprocess,sys
P=pathlib.Path
RAW=1000000000;STEP=10000000;N=100
H="159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc"
def sha(p):
    with P(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(*a,**kw):subprocess.run(list(map(str,a)),check=True,**kw)
def dump(p,r):P(p).write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
def u(n):return struct.pack("<Q",n)
def append(f,p):
    with P(p).open("rb") as src:shutil.copyfileobj(src,f,1<<20)
def member(f,p):
    f.write(u(P(p).stat().st_size)+sha(p).encode());append(f,p)
def xz(src,dst):
    with P(dst).open("wb") as f:run("xz","-6","-c",src,stdout=f)
def machine():
    p=P("population");proof=json.loads(P("accepted/UNIFIED-PLAY.json").read_text());r=json.loads((p/"RESULT.json").read_text());g=json.loads((p/"g2.json").read_text())
    assert proof["independent_exact_streams"]==286 and proof["participants"]==142 and proof["status"]=="PASS"
    assert r["status"]=="PASS" and r["scope"]=="ALL_142_UNIFIED_NATIVE_COLLECTIVE" and r["participants"]==142
    assert sha(p/"ix")==proof["decoder_sha256"]==r["decoder_sha256"]
    assert sha(p/"glyph.bin")==proof["glyph_sha256"]==r["glyph_sha256"]
    assert sha(p/"g2.bank")==g["bank_sha256"]==proof["history"][-1]["bank_sha256"]
    names=["ix","glyph.bin","g2.bank"];sizes={n:(p/n).stat().st_size for n in names}
    assert sum(sizes.values())==562810==proof["totals"]["cold"]["shared_decoder_glyph_bank_bytes"]
    raw=P("machine.raw")
    with raw.open("wb") as f:
        f.write(b"COLTOOL1")
        for n in names:member(f,p/n)
    xz(raw,"machine.xz")
    # Actual pinned native Crown engine, recovered from accepted CIPC34.
    env=dict(os.environ,CROWN_HISTORY=str(P("history.tmp").resolve()),CROWN_HISTORY_RING="16777216")
    run("./engine","encode",raw,"machine.wire","cold",raw.stat().st_size,env=env)
    assert not P("history.tmp").exists()
    xz("engine","engine.xz")
    candidates=[]
    for mode,src,engine in [(0,raw,None),(1,P("machine.xz"),None),(2,P("machine.wire"),P("engine.xz"))]:
        dst=P(f"machine-{mode}.codex")
        with dst.open("wb") as f:
            f.write(b"COLMCH01"+bytes([mode])+u(raw.stat().st_size)+sha(raw).encode()+u(src.stat().st_size)+sha(src).encode()+u(engine.stat().st_size if engine else 0)+(sha(engine).encode() if engine else b"0"*64))
            append(f,src)
            if engine:append(f,engine)
        out=P(f"recovered-{mode}")
        run("./bootstrap","machine",dst,out)
        assert all(sha(out/n)==sha(p/n) for n in names)
        shutil.rmtree(out)
        candidates.append(dict(mode=mode,method=["raw","xz-control","native-crown"][mode],codex_bytes=dst.stat().st_size,bootstrap_bytes=P("bootstrap").stat().st_size,paid_machine_bytes=dst.stat().st_size+P("bootstrap").stat().st_size,exact=True,engine_bytes=engine.stat().st_size if engine else 0))
    win=min(candidates,key=lambda x:x["paid_machine_bytes"])
    out=P("frozen");out.mkdir();shutil.copyfile("bootstrap",out/"bootstrap");shutil.copyfile(f"machine-{win['mode']}.codex",out/"machine.codex")
    rec=dict(status="PASS",scope="CIPC16_EXACT_COLD_PLAYBACK_TOOLS_NOT_FULL_TRAINING_TOOLCHAIN",original_machine_bytes=sum(sizes.values()),members={n:dict(bytes=sizes[n],sha256=sha(p/n)) for n in names},machine_raw_sha256=sha(raw),candidates=candidates,winner=win,bootstrap_sha256=sha(out/"bootstrap"),codex_sha256=sha(out/"machine.codex"),warm_checkpoint_bytes=(p/"g2.xz").stat().st_size,training_bytes_read=0)
    dump(out/"MACHINE.json",rec);print("COLLECTIVE_MACHINE_FREEZE|"+json.dumps(rec,sort_keys=True),flush=True)
def prepare():
    src=P("enwik9");assert src.stat().st_size==RAW and sha(src)==H
    rows=[]
    with src.open("rb") as f:
        for i in range(N):
            p=P("groups")/str(i//10);p.mkdir(parents=True,exist_ok=True)
            b=f.read(STEP);assert len(b)==STEP;name=f"{i:03}.raw";(p/name).write_bytes(b)
            rows.append(dict(index=i,bytes=STEP,sha256=hashlib.sha256(b).hexdigest()))
        assert not f.read(1)
    dump("SOURCE.json",dict(source_bytes=RAW,source_sha256=H,rows=rows))
def encode(group):
    f=P("frozen");m=json.loads((f/"MACHINE.json").read_text())
    assert sha(f/"bootstrap")==m["bootstrap_sha256"] and sha(f/"machine.codex")==m["codex_sha256"]
    os.chmod(f/"bootstrap",0o700);run(f/"bootstrap","machine",f/"machine.codex","tools")
    p=P("tools");assert all(sha(p/n)==r["sha256"] for n,r in m["members"].items())
    src=json.loads(P("SOURCE.json").read_text());assert src["source_sha256"]==H and src["source_bytes"]==RAW
    out=P("encoded");out.mkdir();rows=[];env=dict(os.environ)
    for k in ("WARM_INITIAL_STATE","WARM_FINAL_STATE","WIDE_PREFIX"):env.pop(k,None)
    for i in range(10*group,10*group+10):
        r=src["rows"][i];assert r["index"]==i
        raw=P("input")/f"{i:03}.raw";assert raw.stat().st_size==STEP and sha(raw)==r["sha256"]
        arc=out/f"{i:03}.arc"
        with raw.open("rb") as inp,arc.open("wb") as dst:run(p/"ix","real-encode",p/"glyph.bin",p/"g2.bank","cold",stdin=inp,stdout=dst,env=env)
        assert 0<arc.stat().st_size<=16000000
        back=P("back")
        with arc.open("rb") as inp,back.open("wb") as dst:run(p/"ix","real-decode",p/"glyph.bin",p/"g2.bank","cold",stdin=inp,stdout=dst,env=env)
        assert back.stat().st_size==STEP and sha(back)==r["sha256"];back.unlink();raw.unlink()
        row=dict(r,archive_bytes=arc.stat().st_size,archive_sha256=sha(arc));rows.append(row)
        print("COLLECTIVE_ENCODE|"+json.dumps(row,sort_keys=True),flush=True)
    dump(out/"RESULT.json",dict(status="PASS",group=group,rows=rows))
def pack():
    f=P("frozen");m=json.loads((f/"MACHINE.json").read_text());src=json.loads(P("SOURCE.json").read_text())
    assert sha(f/"bootstrap")==m["bootstrap_sha256"] and sha(f/"machine.codex")==m["codex_sha256"]
    assert src["source_bytes"]==RAW and src["source_sha256"]==H
    out=P("root");out.mkdir();shutil.copyfile(f/"bootstrap",out/"bootstrap")
    total=0
    with (out/"collective.codex").open("wb") as o:
        append(o,f/"machine.codex");o.write(b"COLBODY1"+u(RAW)+H.encode()+u(N))
        for g in range(10):
            p=P("results")/f"collective-body-{g}";r=json.loads((p/"RESULT.json").read_text())
            assert r["status"]=="PASS" and r["group"]==g and len(r["rows"])==10
            for j,v in enumerate(r["rows"]):
                i=g*10+j;s=src["rows"][i];assert all(v[k]==s[k] for k in ("index","bytes","sha256")) and v["index"]==i
                a=p/f"{i:03}.arc";assert a.stat().st_size==v["archive_bytes"] and sha(a)==v["archive_sha256"]
                o.write(u(v["bytes"])+v["sha256"].encode());member(o,a);total+=a.stat().st_size
    paid=sum(p.stat().st_size for p in out.iterdir())
    rec=dict(status="FROZEN",source_bytes=RAW,source_sha256=H,paid_startup_bytes=paid,body_payload_bytes=total,machine=m,records=N,record_bytes=STEP,predictor_resets=True,bootstrap_sha256=sha(out/"bootstrap"),codex_sha256=sha(out/"collective.codex"),bpc_numerator=8*paid,bpc_denominator=RAW)
    P("receipt").mkdir();dump("receipt/RESULT.json",rec);print("COLLECTIVE_FULL_FREEZE|"+json.dumps(rec,sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="machine":machine()
    elif sys.argv[1]=="prepare":prepare()
    elif sys.argv[1]=="encode":encode(int(sys.argv[2]))
    elif sys.argv[1]=="pack":pack()
    else:raise ValueError("command")
