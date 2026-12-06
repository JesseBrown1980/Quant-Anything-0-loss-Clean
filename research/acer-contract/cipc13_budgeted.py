#!/usr/bin/env python3
"""Choose retained adaptive state by full validation cost, not test cost.
Reuse verified 128 MB corpus; disjoint validation and evaluation regions.
No new claim of corpus independence. Retention changes model state, not data.
"""
import hashlib,json,pathlib,subprocess,tempfile
P=pathlib.Path
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(*a,**kw):return subprocess.run([str(x) for x in a],check=True,timeout=3600,**kw)
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True,indent=2)+"\n")
src=P("accepted-long");r=json.loads((src/"RESULT.json").read_text())
assert r["status"]=="PASS" and r["scope"]=="WIKI10_CONTINUOUS_128MB_MEMORY_AMORTIZATION"
assert all(sha(src/k)==v for k,v in r["members"].items())
exe=P("work/ix-budgeted-memory").resolve();out=P("budget-result");out.mkdir()
for k in ("glyph.bin","bank.bin"):(out/k).write_bytes((src/k).read_bytes())
(out/"ix").write_bytes(exe.read_bytes())
g=out/"glyph.bin";b=out/"bank.bin"
with tempfile.TemporaryDirectory() as td:
    d=P(td);whole=d/"whole.bin";old=src/"ix";old.chmod(0o700)
    with (src/"cold.arc").open("rb") as f,whole.open("wb") as w:
        z=call(old.resolve(),"long-decode",g,b,"cold",stdin=f,stdout=w,stderr=subprocess.PIPE)
    row=next(v for v in r["rows"] if v["arm"]=="cold")
    assert whole.stat().st_size==128_000_000 and sha(whole)==row["raw_sha256"] and z.stderr.decode().strip()==row["receipt"]
    val=d/"validation.bin";test=d/"test.bin"
    with whole.open("rb") as f:
        val.write_bytes(f.read(8_000_000))
        f.seek(32_000_000);test.write_bytes(f.read(32_000_000))
    assert val.stat().st_size==8_000_000 and test.stat().st_size==32_000_000
    whole.unlink()
    packed=d/"old-packed.bin"
    with packed.open("wb") as f:call("xz","-dc",src/"checkpoint.xz",stdout=f)
    full=d/"full.state"
    if r["checkpoint_mode"]=="original":packed.rename(full)
    else:call(exe,"delta-restore",g,b,packed,full)
    assert sha(full)==r["checkpoint_raw_sha256"]
    def encode(raw,state,arc):
        with raw.open("rb") as f,arc.open("wb") as w:
            z=call(exe,"long-encode",g,b,state,stdin=f,stdout=w,stderr=subprocess.PIPE)
        return z.stderr.decode().strip()
    def verify(raw,state,arc,receipt):
        back=d/"back.bin"
        with arc.open("rb") as f,back.open("wb") as w:
            z=call(exe,"long-decode",g,b,state,stdin=f,stdout=w,stderr=subprocess.PIPE)
        assert sha(back)==sha(raw) and back.stat().st_size==raw.stat().st_size and z.stderr.decode().strip()==receipt
        back.unlink()
    candidates=[];best=None
    for mode in ("cold","full","base","hot8","hot32","hot128"):
        state="cold";n=0;packmode="cold";h=None;retention=None
        ck=d/(mode+".xz")
        if mode!="cold":
            state=full if mode=="full" else d/(mode+".state")
            if mode!="full":retention=call(exe,"retain-"+mode,g,b,full,state,capture_output=True).stdout.decode().strip()
            h=sha(state);delta=d/"delta.bin";rest=d/"restored.bin"
            call(exe,"delta-sparse",g,b,state,delta,capture_output=True)
            sparse=call("xz","-3","-c",delta,capture_output=True).stdout
            original=call("xz","-3","-c",state,capture_output=True).stdout
            packmode,data=min((("sparse",sparse),("original",original)),key=lambda x:(len(x[1]),x[0]))
            ck.write_bytes(data);n=len(data)
            delta.write_bytes(call("xz","-dc",ck,capture_output=True).stdout)
            if packmode=="sparse":call(exe,"delta-restore",g,b,delta,rest,capture_output=True)
            else:delta.rename(rest)
            assert sha(rest)==h;rest.unlink()
        arc=d/"val.arc";receipt=encode(val,state,arc);verify(val,state,arc,receipt)
        cost=arc.stat().st_size+n
        rec={"mode":mode,"checkpoint_mode":packmode,"checkpoint_bytes":n,"state_sha256":h,"validation_archive_bytes":arc.stat().st_size,"validation_cost":cost,"retention_receipt":retention}
        candidates.append(rec);print("BUDGET_CANDIDATE|"+json.dumps(rec,sort_keys=True),flush=True)
        if best is None or cost<best["validation_cost"]:
            best=rec
            if mode!="cold":
                (d/"chosen.state").write_bytes(state.read_bytes())
                (out/"checkpoint.xz").write_bytes(ck.read_bytes())
        if mode not in ("cold","full"):state.unlink()
        if mode!="cold":ck.unlink()
    chosen="cold" if best["mode"]=="cold" else d/"chosen.state"
    # No evaluation bytes were used to select the retained model.
    common=sum((out/k).stat().st_size for k in ("ix","glyph.bin","bank.bin"))
    rows=[]
    for arm,state,n in (("cold","cold",0),("selected",chosen,best["checkpoint_bytes"])):
        arc=out/(arm+".arc");receipt=encode(test,state,arc);verify(test,state,arc,receipt)
        rec={"arm":arm,"raw_bytes":test.stat().st_size,"raw_sha256":sha(test),"archive_bytes":arc.stat().st_size,"archive_sha256":sha(arc),"checkpoint_bytes":n,"member_bytes":common+n+arc.stat().st_size,"receipt":receipt}
        rows.append(rec);print("BUDGET_EVAL|"+json.dumps(rec,sort_keys=True),flush=True)
    if chosen=="cold":assert not (out/"checkpoint.xz").exists()
    files=["ix","glyph.bin","bank.bin","cold.arc","selected.arc"]+(["checkpoint.xz"] if chosen!="cold" else [])
    dump(out/"RESULT.json",{"status":"PASS","scope":"VALIDATION_SELECTED_BUDGETED_MEMORY","source_sha256":row["raw_sha256"],"source_previously_evaluated":True,"validation_offset":0,"validation_bytes":8_000_000,"validation_sha256":sha(val),"test_offset":32_000_000,"candidates":candidates,"selected":best,"rows":rows,"members":{k:sha(out/k) for k in files}})
