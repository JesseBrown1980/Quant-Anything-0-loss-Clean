#!/usr/bin/env python3
"""CIPC26 authenticated source restoration and matched Crown arms."""
import hashlib,json,pathlib,subprocess,sys,shutil,os
P=pathlib.Path
B=P("bundle").resolve(); S=P("source-tools").resolve()
def sha(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def call(*a,**kw):return subprocess.run(list(map(str,a)),check=True,**kw)
def write(p,x):p.write_text(json.dumps(x,sort_keys=True,indent=2)+"\n")
def check(root):
    call("sha256sum","-c","SHA256SUMS",cwd=root)
def keys():
    c=P("prior-core");a=P("prior-all")
    check(c);check(a)
    core=json.loads((c/"CIPC-CORE.json").read_text())
    allr=json.loads((a/"INDIVIDUAL-RESULT.json").read_text())
    assert core["status"]==allr["status"]=="PASS" and core["wiki_holdout_part"]==19 and core["wiki_train_bytes"]==9500000000
    assert allr["exposure"]["A-all"]==allr["exposure"]["WA-all"]=={"participants":142,"bytes":5056270056}
    for name,root,old,rec,stack in (("W",c,"W",core,"W"),("A",a,"A-all",allr,"A-all"),("WA",a,"WA-all",allr,"WA-all")):
        src=root/(old+".key.xz");shutil.copyfile(src,B/(name+".key.xz"))
        row=next(x for x in rec["rows"] if x["stack"]==stack and x["domain"]=="w")
        expected=row.get("frozen_key_bytes",row.get("key_bytes"))
        assert src.stat().st_size==expected
        raw=P("check.key")
        with raw.open("wb") as f:call("xz","-dc",src,stdout=f)
        assert raw.stat().st_size==33554432
        write(B/(name+".json"),{"arm":name,"source_artifact":root.name,"source_receipt_sha256":sha(root/("CIPC-CORE.json" if name=="W" else "INDIVIDUAL-RESULT.json")),"key_xz_sha256":sha(src),"raw_sha256":sha(raw),"key_xz_bytes":src.stat().st_size,"wiki_training_parts":19 if name!="A" else 0,"gguf_participants":142 if name!="W" else 0})
        raw.unlink()
    write(B/"cold.json",{"arm":"cold","key_xz_bytes":0})
def source(idx,limit=500000000):
    m=json.loads((S/"wiki10.json").read_text());r=m["parts"][idx]
    assert m["source_run"]==46547067299 and m["source_sha256"]=="b7419346497fd83c3eb6db5069b6c5f001fd28f6ff3791bbb08c29cd21c6a729" and not m["historical_match"]
    p=P("source-rooms");p.mkdir()
    call("gh","run","download",m["source_run"],"-n",f"wiki10-quant-part-{idx:02}","-D",p)
    assert sha(p/"rooms.bin")==r["rooms_sha256"] and sha(p/"stubs.bin")==r["stubs_sha256"]
    with P("recovery.key").open("wb") as f:call("xz","-dc",S/"source-recovery.key.xz",stdout=f)
    call(S/"quant","unpack","recovery.key",2,p/"rooms.bin","full.bin")
    assert P("full.bin").stat().st_size==500000000 and sha("full.bin")==r["raw_sha256"]
    P("recovery.key").unlink();shutil.rmtree(p)
    if limit==500000000:P("full.bin").rename("input.bin")
    else:
        with open("full.bin","rb") as f:P("input.bin").write_bytes(f.read(limit))
        P("full.bin").unlink()
    assert P("input.bin").stat().st_size==limit
    return {"part":idx,"bytes":limit,"sha256":sha("input.bin"),"full_part_sha256":r["raw_sha256"]}
def key(arm):
    d=json.loads((B/(arm+".json")).read_text())
    if arm=="cold":return "cold",0,(B/(arm+".json")).stat().st_size
    p=B/(arm+".key.xz");assert sha(p)==d["key_xz_sha256"] and p.stat().st_size==d["key_xz_bytes"]
    with P("expert.key").open("wb") as f:call("xz","-dc",p,stdout=f)
    assert sha("expert.key")==d["raw_sha256"]
    return "expert.key",p.stat().st_size,(B/(arm+".json")).stat().st_size
def encode(arm,inp,out):
    out.mkdir(exist_ok=True)
    k,kb,mb=key(arm);n=inp["bytes"];h=inp["sha256"]
    assert sha("input.bin")==h
    with (out/"encode.log").open("w") as log:call("/usr/bin/time","-v","-o",out/"encode.time",B/"crown","encode","input.bin","payload",11,k,stdout=log)
    P("sha.raw").write_bytes(bytes.fromhex(h))
    with (out/"archive.fnl").open("wb") as f:call(B/"fnl","pack",n,"sha.raw",f"cipc26-{arm}","payload",stdout=f)
    P("payload").unlink();P("sha.raw").unlink()
    if k!="cold":P(k).unlink()
    r=dict(inp,arm=arm,archive_bytes=(out/"archive.fnl").stat().st_size,archive_sha256=sha(out/"archive.fnl"),shared_key_bytes=kb,shared_descriptor_bytes=mb,shared_decoder_bytes=(B/"crown").stat().st_size+(B/"fnl").stat().st_size,decoder_sha256=sha(B/"crown"),status="ENCODED")
    write(out/"RESULT.json",r);return r
def decode(src,out):
    r=json.loads((src/"RESULT.json").read_text());assert r["status"]=="ENCODED"
    arm=r["arm"];k,kb,mb=key(arm)
    assert r["shared_key_bytes"]==kb and r["shared_descriptor_bytes"]==mb and sha(B/"crown")==r["decoder_sha256"]
    assert sha(src/"archive.fnl")==r["archive_sha256"] and (src/"archive.fnl").stat().st_size==r["archive_bytes"]
    call(B/"fnl","unpack",src/"archive.fnl","unpacked")
    assert (P("unpacked/size")).read_text()==str(r["bytes"]) and P("unpacked/source.sha256").read_bytes().hex()==r["sha256"] and P("unpacked/mode").read_text()==f"cipc26-{arm}"
    out.mkdir(exist_ok=True)
    with (out/"decode.log").open("w") as log:call("/usr/bin/time","-v","-o",out/"decode.time",B/"crown","decode","unpacked/0","restored.bin",11,k,stdout=log)
    assert P("restored.bin").stat().st_size==r["bytes"] and sha("restored.bin")==r["sha256"]
    def meters(p):return [s.replace("phase=encode","phase=decode") for s in p.read_text().splitlines() if s.startswith(("HIERARCHY_METER|","BOUNDED_MATCH|","CALIBRATED_METER|","COLLECTIVE_METER|"))]
    assert meters(src/"encode.log")==meters(out/"decode.log")
    P("restored.bin").unlink();shutil.rmtree("unpacked")
    if k!="cold":P(k).unlink()
    r["status"]="PASS";r["restore_sha256"]=r["sha256"];write(out/"RESULT.json",r)
    print("CROWN_COLLECTIVE|"+json.dumps(r,sort_keys=True),flush=True);return r
def pilot():
    inp=source(0,10000000);rows=[]
    # Matched cold parity against the original integer wrapper on the same source.
    call(S/"reference","encode","input.bin","reference.bin",11)
    call(B/"crown","encode","input.bin","cold.bin",11,"cold")
    assert sha("reference.bin")==sha("cold.bin")
    P("reference.bin").unlink();P("cold.bin").unlink()
    for arm in ("cold","W","A","WA"):
        src=P("pilot-"+arm);encode(arm,inp,src)
        # Keep input only between pilot arms, never as a published artifact.
        r=decode(src,P("pilot-result-"+arm));rows.append(r);shutil.rmtree(src)
    P("input.bin").unlink()
    base=rows[0];winner=min(rows[1:],key=lambda r:(r["archive_bytes"],r["arm"]))
    candidate=winner["arm"] if winner["archive_bytes"]<base["archive_bytes"] else "cold"
    P("pilot-receipt").mkdir();write(P("pilot-receipt/RESULT.json"),{"status":"PASS","scope":"TRAINING_OVERLAP_SCREEN_NOT_HOLDOUT","cold_parity":True,"candidate":candidate,"rows":rows})
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("arms="+json.dumps(["cold"] if candidate=="cold" else ["cold",candidate])+"\n")
def decide():
    pilot=json.loads(P("pilot-receipt/RESULT.json").read_text());candidate=pilot["candidate"]
    rows=[json.loads(p.read_text()) for p in sorted(P("gate-receipts").glob("*/RESULT.json"))]
    assert len(rows)==(1 if candidate=="cold" else 2)
    assert all(r["status"]=="PASS" and r["part"]==19 and r["bytes"]==500000000 for r in rows)
    base=next(r for r in rows if r["arm"]=="cold")
    def cost(r):return r["archive_bytes"]+r["shared_key_bytes"]+r["shared_descriptor_bytes"]+r["shared_decoder_bytes"]
    selected=min(rows,key=lambda r:(cost(r),r["arm"]!="cold"))["arm"]
    arms=["cold"] if selected=="cold" else ["cold",selected]
    matrix=[{"part":i,"arm":arm} for i in range(19) for arm in arms]
    P("decision").mkdir();write(P("decision/RESULT.json"),{"status":"PASS","scope":"PART19_PAID_SELECTION","selected":selected,"rows":rows,"pilot_candidate":candidate,"related_GGUF_overlap_not_ruled_out":True})
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("matrix="+json.dumps(matrix,separators=(",",":"))+"\n")
def fanin():
    d=json.loads(P("decision/RESULT.json").read_text());m=json.loads(P("wiki10.json").read_text())
    arms=["cold"] if d["selected"]=="cold" else ["cold",d["selected"]]
    rows=[json.loads(p.read_text()) for p in sorted(P("full-receipts").glob("*/RESULT.json"))]+[r for r in d["rows"] if r["arm"] in arms]
    results=[]
    for arm in arms:
        rr=sorted((r for r in rows if r["arm"]==arm),key=lambda r:r["part"]);assert len(rr)==20
        for i,r in enumerate(rr):
            assert r["status"]=="PASS" and r["part"]==i and r["bytes"]==500000000 and r["sha256"]==r["restore_sha256"]==m["parts"][i]["raw_sha256"]
        shared={tuple(r[k] for k in ("shared_key_bytes","shared_descriptor_bytes","shared_decoder_bytes","decoder_sha256")) for r in rr};assert len(shared)==1
        k,meta,dec,_=shared.pop();payload=sum(r["archive_bytes"] for r in rr)
        results.append({"arm":arm,"raw_bytes":10000000000,"archive_bytes":payload,"shared_key_bytes":k,"shared_descriptor_bytes":meta,"shared_decoder_bytes":dec,"member_bytes":payload+k+meta+dec,"bpc_numerator":8*(payload+k+meta+dec),"bpc_denominator":10000000000,"exact_parts":20})
    P("full-result").mkdir();write(P("full-result/RESULT.json"),{"status":"PASS","scope":"20_INDEPENDENT_500MB_CROWN_STREAMS","source_sha256_from_previously_verified_ordered_fanin":m["source_sha256"],"new_full_concat_sha256_computed":False,"results":results,"rows":rows,"training_overlap_parts_0_18":True,"decoder_transport_overhead_excluded":True})
    print("CROWN_WIKI10_FANIN|"+json.dumps(results,sort_keys=True),flush=True)
if __name__=="__main__":
    cmd=sys.argv[1]
    if cmd=="keys":keys()
    elif cmd=="pilot":pilot()
    elif cmd=="encode":
        r=encode(sys.argv[3],source(int(sys.argv[2])),P("encoded"));P("input.bin").unlink()
    elif cmd=="decode":
        assert not P("input.bin").exists() and not P("source-tools").exists();decode(P("encoded"),P("verified"))
    elif cmd=="decide":decide()
    elif cmd=="fanin":fanin()
    else:raise ValueError(cmd)
