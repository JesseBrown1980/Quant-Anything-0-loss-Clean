#!/usr/bin/env python3
"""Live recursive admission with three-frame prospective cost, fixed old
addresses, exact undo, and a separate forced-admission structural control."""
import json,pathlib,struct,subprocess,sys,tempfile,tarfile
import bitmap_probes as bp
import persistent_addresses as pa
import shared_recursive_ranking as sr
import recursive_continuous as rc
from transfer_learning import W,sha,require,read_tar,tarwrite
FRAME=65520
INPUT_PIN="093bc99624f23f94e1b18d2aa8d92a00da022026a0b5f4e4453f39b346b3c7ae"
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def rank():
    rows=[];exp={}
    for line in sys.stdin:
        a,b,n,x,y=line.split();a,b,n=map(int,(a,b,n))
        for i,v in ((a,bytes.fromhex(x)),(b,bytes.fromhex(y))):
            require(exp.setdefault(i,v)==v)
        rows.append(((a,b),n))
    require(4<=len(rows)<=81 and rows==sorted(rows,key=lambda r:(-r[1],r[0])))
    values=[exp.get(i,b"") for i in range(max(exp)+1)]
    chosen,receipt=sr.Ranker(True).select("hybrid_anchor",rows,values,4)
    for (a,b),n in chosen:print(a,b)
def build():
    bp.build()
    s=(W/"ix-bitmap.rs").read_text()
    marker="fn ix_run(enc:bool,"
    require(s.count(marker)==1)
    s=s.replace(marker,(pathlib.Path(__file__).with_name("ix_append_address.rs").read_text()+"\n"+
        pathlib.Path(__file__).with_name("ix_live_admission.rs").read_text()+"\n"+marker),1)
    marker='  "stream-encode" if a.len()>=6=>'
    require(s.count(marker)==1)
    s=s.replace(marker,'''  "live-learn" if a.len()==8=>live_run(dict,&a[3],&a[4],&a[5],&a[6],&a[7]),
'''+marker,1)
    (W/"ix-live.rs").write_text(s)
def append_call(exe,args,raw):
    z=subprocess.run([str(exe),*args],input=raw,capture_output=True,check=True,timeout=600)
    lines=z.stderr.splitlines();require(lines and lines[-1].startswith(b"APP_ACCEPT|") and all(v.startswith(b"APP_EPOCH|") for v in lines[:-1]))
    return z.stdout,[rc.fields(v) for v in lines[:-1]],rc.fields(lines[-1])
def check_live(rows,arm,arc,raw,blobs):
    require(rows[-1].startswith(b"LIVE_FINAL|"))
    final=rc.fields(rows[-1]);rounds=[];trials=[]
    for line in rows[:-1]:
        if line.startswith(b"LIVE_TRIAL|"):trials.append(rc.fields(line))
        else:
            require(line.startswith(b"LIVE_ROUND|"));r=rc.fields(line)
            j=len(rounds);require(int(r["round"])==j and len(trials)==int(r["tested"])+1)
            require(all(int(x["round"])==j and int(x["index"])==i for i,x in enumerate(trials)))
            costs=[int(x["cost"]) for x in trials];winner=int(r["winner"])
            require(winner==(1 if arm=="forced" and j==0 else min(range(len(costs)),key=lambda i:(costs[i],i))))
            require(int(r["gain"])==costs[0]-costs[winner])
            rounds.append({"receipt":r,"trials":trials});trials=[]
    require(len(rounds)==2 and not trials)
    require(int(final["admissions"])==sum(int(r["receipt"]["winner"])>0 for r in rounds)==len(blobs)-1)
    require(int(final["trials"])==sum(len(r["trials"]) for r in rounds) and int(final["payload_digests"])==3*int(final["trials"]))
    require(final["raw_sha256"]==sha(raw) and final["archive_sha256"]==sha(arc) and int(final["archive_bytes"])==len(arc))
    require(final["initializations"]=="1")
    return final,rounds
def run(mode):
    require(mode in ("copy","bitmap"))
    source=pathlib.Path("previous");c=json.loads((source/"CAPSULE.json").read_text())
    require(c["sha256"]==sr.CAP and c["generation"]==3)
    items=read_tar(source/"CAPSULE.tar",c["sha256"],c["members"])
    g=items["glyph.bin"];initial=items["cumulative_cold.bank"];require(sha(initial)==sr.PIN)
    ip=pathlib.Path("new-input");q=json.loads((ip/"INPUT.json").read_text());require(q["sha256"]==INPUT_PIN)
    data=read_tar(ip/"INPUT.tar",q["sha256"],q["members"])
    a=pathlib.Path("accepted");p=json.loads((a/"BANKS.json").read_text())
    frozen=read_tar(a/"BANKS.tar",p["sha256"],p["members"]);require(frozen["glyph.bin"]==g)
    out=pathlib.Path("result");out.mkdir();records={};work={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);glyph=root/"glyph.bin";glyph.write_bytes(g)
        initial_path=root/"initial.bank";initial_path.write_bytes(initial)
        exe=root/"live";exe.write_bytes((W/"ix-live").read_bytes());exe.chmod(0o700)
        decoder=root/"ix";decoder.write_bytes(frozen["ix"]);decoder.chmod(0o700)
        worker=str(pathlib.Path(__file__).resolve())
        for d,arm in [(d,a) for d in sr.FILES for a in ("frequency","hybrid")]+[("mr","forced")]:
            name=f"{d}-{arm}";dest=root/name
            raw=data[f"{d}-0.bin"][:FRAME]+data[f"{d}-1.bin"][:3*FRAME]+data[f"{d}-2.bin"][:3*FRAME]+data[f"{d}-3.bin"][:FRAME]
            require(len(raw)==8*FRAME)
            z=subprocess.run([str(exe),"live-learn",str(glyph),str(initial_path),str(dest),worker,mode,arm],
                  input=raw,capture_output=True,check=True,timeout=600)
            ws=z.stderr.splitlines();require(ws and ws[-1].startswith(b"LIVE_WORK|"))
            w={k:int(v) for k,v in rc.fields(ws[-1]).items()}
            paths=sorted(dest.glob("bank-*.bin"));blobs=[v.read_bytes() for v in paths]
            require(1<=len(paths)<=3 and blobs[0]==initial)
            arc=(dest/"stream.bin").read_bytes();schedule=(dest/"schedule.bin").read_bytes()
            final,rounds=check_live(z.stdout.splitlines(),arm,arc,raw,blobs)
            require(w["full_clones"]==(int(final["trials"]) if mode=="copy" else 0))
            require(w["rollbacks"]==(int(final["trials"]) if mode=="bitmap" else 0))
            if arm=="forced":require(int(final["admissions"])>=1)
            refs,churn=pa.reference(g,blobs);require(refs[-1]["global_ids"]==int(final["global_ids"]))
            for j,b in enumerate(blobs[1:],1):
                before=rc.parse(g,blobs[j-1]);after=rc.parse(g,b)
                require(after[:-1]==before)
            args=[str(glyph),"eager","continuous",str(dest/"schedule.bin"),*map(str,paths)]
            eager,epochs,rec=append_call(decoder,["append-encode",*args],raw)
            require(eager==arc and rec["state_sha256"]==final["state_sha256"] and rec["initializations"]=="1")
            for e in epochs:
                i=int(e["visible"])-1;require(e["map_sha256"]==refs[i]["map_sha256"])
            decoded,de,dr=append_call(decoder,["append-decode",str(glyph),"staged",*map(str,paths)],arc)
            expected=dict(rec);expected["phase"]="decode"
            require(decoded==raw and de==epochs and dr==expected)
            members={"ix":frozen["ix"],"glyph.bin":g,"stream.bin":arc,**{v.name:v.read_bytes() for v in paths}}
            manifest={"name":name,"members":{k:sha(v) for k,v in members.items()},"receipt":rec,"epochs":epochs}
            members["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True)+"\n").encode()
            package=out/f"{name}.tar";tarwrite(package,members)
            records[name]={"final":final,"rounds":rounds,"receipt":rec,"epochs":epochs,"package_sha256":sha(package.read_bytes()),
                "package_bytes":package.stat().st_size,"archive_bytes":len(arc),"bank_bytes":sum(map(len,blobs)),
                "manifest_sha256":sha(members["MANIFEST.json"]),"bank_count":len(blobs),"prefix_maps":refs}
            work[name]=w
    r={"scope":"LIVE_MULTI_FRAME_RECURSIVE_ADMISSION","runs":records,"raw_bytes_per_run":8*FRAME,"initializations_per_run":1,
       "logical_trials":sum(int(v["final"]["trials"]) for v in records.values()),
       "candidate_payload_digests":sum(int(v["final"]["payload_digests"]) for v in records.values()),
       "natural_admissions":sum(int(v["final"]["admissions"]) for k,v in records.items() if not k.endswith("-forced")),
       "forced_control_admissions":int(records["mr-forced"]["final"]["admissions"]),
       "source_input_sha256":INPUT_PIN,"decoder_sha256":sha(frozen["ix"]),"source_reused":True,
       "horizon_frames":3,"rank_shortlist_max":81,"trial_budget_max":4,
       "holdout_used_for_selection":False,"ranking_model_weights_updated":False,
       "cost_scope":"THREE_RANGE_PAYLOADS_PLUS_ENTIRE_NEW_BANK_IF_ADMITTED",
       "stable_addresses":True,"decoder_model_bytes":0,"decoder_trial_state_bytes":0}
    dump(out/"RANKING.json",r);dump(out/"COUNTS.json",{"mode":mode,"runs":work})
def play():
    source=pathlib.Path("result");r=json.loads((source/"RANKING.json").read_text());count=0
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for name,m in r["runs"].items():
            p=source/f"{name}.tar";require(p.stat().st_size==m["package_bytes"] and sha(p.read_bytes())==m["package_sha256"])
            with tarfile.open(p,"r:") as z:
                ms=z.getmembers();require(len(ms)==4+m["bank_count"] and len({v.name for v in ms})==len(ms))
                require(all(v.isfile() and 0<v.size<=8_000_000 for v in ms))
                items={v.name:z.extractfile(v).read() for v in ms}
            mb=items.pop("MANIFEST.json");require(sha(mb)==m["manifest_sha256"]);man=json.loads(mb)
            names=[f"bank-{i:02}.bin" for i in range(m["bank_count"])]
            require(man["name"]==name and set(items)==set(man["members"])=={"ix","glyph.bin","stream.bin",*names})
            require(all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==r["decoder_sha256"])
            require(man["receipt"]==m["receipt"] and man["epochs"]==m["epochs"])
            refs,_=pa.reference(items["glyph.bin"],[items[k] for k in names]);require(refs==m["prefix_maps"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
            glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"]);paths=[]
            for k in names:
                v=root/k;v.write_bytes(items[k]);paths.append(str(v))
            expected=dict(m["receipt"]);expected["phase"]="decode"
            raw,epochs,rec=append_call(exe,["append-decode",str(glyph),"staged",*paths],items["stream.bin"])
            require(len(raw)==r["raw_bytes_per_run"] and sha(raw)==m["final"]["raw_sha256"] and rec==expected and epochs==m["epochs"])
            count+=1
    require(count==7)
    r.update(status="PASS",isolated_package_decodes=count,exact_segments=count*8,independent_receipt_match=True,
      eager_archive_matches=count,production_promotion="NONE_AUTOMATIC")
    dump(pathlib.Path("LIVE-ACCEPT.json"),r);print("LIVE_ADMISSION_ACCEPT|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    if len(sys.argv)==1:rank()
    elif sys.argv[1]=="build":build()
    elif sys.argv[1]=="run":run(sys.argv[2])
    elif sys.argv[1]=="play":play()
    else:raise SystemExit("unknown mode")
