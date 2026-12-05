#!/usr/bin/env python3
"""Three successive sources, adaptive activation vs cumulative and fresh.
Only canonical bank bytes cross generation boundaries; predictors restart
at each distinct source. Each generation's holdout is excluded from selection."""
import hashlib,json,os,pathlib,struct,subprocess,sys,tempfile,zipfile
import live_delta_admission as ld
import live_recursive_admission as lr
import delta_bank_transport as dt
import persistent_addresses as pa
import recursive_continuous as rc
import shared_recursive_ranking as sr
from variable_external_learning import bank
from silesia_frozen_transfer import CORPUS
from transfer_learning import W,N,sha,require,read_tar,tarwrite
FILES=("webster","mozilla","osdb")
OFFS=(6050000,7050000,8050000,9050000)
ARMS=("adaptive","cumulative","fresh")
FRAME=lr.FRAME
MR_PACKAGE="b2a95ab64ab5798f833cccd5fbcaa172aa8e1e48a6ab3b7f58c01a809375c1ea"
MR_BANK="1ac871aa6a7bcbae18531015641734417781c3e427020c3830ae220b147f0cf3"
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def prepare():
    out=pathlib.Path("new-input");out.mkdir();data={};rows=[]
    for d in FILES:
        size,md5=CORPUS[d]
        with zipfile.ZipFile(pathlib.Path("corpus")/(d+".zip")) as z:
            ms=[v for v in z.infolist() if not v.is_dir() and pathlib.PurePosixPath(v.filename).name==d]
            require(len(ms)==1 and ms[0].file_size==size);raw=z.read(ms[0])
        require(len(raw)==size and hashlib.md5(raw).hexdigest()==md5)
        spans=sorted((i,i+N) for i in [0,N,2*N,3*N,4*N,size//2,*OFFS])
        require(all(x[1]<=y[0] for x,y in zip(spans,spans[1:])) and spans[-1][1]<=size)
        for j,off in enumerate(OFFS):
            v=raw[off:off+N];require(len(v)==N);k=f"{d}-{j}.bin";data[k]=v
            rows.append({"name":k,"offset":off,"sha256":sha(v),"source_sha256":sha(raw),"source_md5":md5})
    require(len(data)==12 and len(set(map(sha,data.values())))==12)
    tarwrite(out/"INPUT.tar",data);dump(out/"INPUT.json",{"sha256":sha((out/"INPUT.tar").read_bytes()),"members":{k:sha(v) for k,v in data.items()},"rows":rows})
def calibrate(root,decoder,glyph,g,b,cal,i):
    p=root/f"cal-{i}.bank";p.write_bytes(b)
    schedule=root/"cal.schedule";schedule.write_bytes(struct.pack("<IBB",len(cal),0,1))
    arc,epochs,receipt=lr.append_call(decoder,["append-encode",str(glyph),"staged","continuous",str(schedule),str(p)],cal)
    raw,de,dr=lr.append_call(decoder,["append-decode",str(glyph),"staged",str(p)],arc)
    expected=dict(receipt);expected["phase"]="decode";require(raw==cal and de==epochs and dr==expected)
    packed,_=dt.reference(g,[b])
    return {"bank_sha256":sha(b),"archive_bytes":len(arc),"pack_bytes":len(packed),"cost":len(arc)+len(packed),"archive_sha256":sha(arc)}
def run(mode):
    require(mode in ("copy","bitmap"))
    c=json.loads(pathlib.Path("previous/CAPSULE.json").read_text());require(c["sha256"]==sr.CAP)
    items=read_tar(pathlib.Path("previous/CAPSULE.tar"),c["sha256"],c["members"]);g=items["glyph.bin"];initial=items["cumulative_cold.bank"];require(sha(initial)==sr.PIN)
    decoder,g2=ld.load_decoder();require(g==g2)
    q=json.loads(pathlib.Path("new-input/INPUT.json").read_text())
    data=read_tar(pathlib.Path("new-input/INPUT.tar"),q["sha256"],q["members"]);require(set(data)=={f"{d}-{j}.bin" for d in FILES for j in range(4)})
    prior=pathlib.Path("learned/mr-frequency-delta.tar");require(sha(prior.read_bytes())==MR_PACKAGE)
    seed=dt.unpack_tar(prior);m=json.loads(seed.pop("MANIFEST.json"))
    require(set(seed)==set(m["members"]) and all(sha(v)==m["members"][k] for k,v in seed.items()) and seed["ix"]==decoder and seed["glyph.bin"]==g)
    out=pathlib.Path("result");out.mkdir();records={};work={};generations=[]
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);glyph=root/"glyph.bin";glyph.write_bytes(g)
        dec=root/"ix";dec.write_bytes(decoder);dec.chmod(0o700)
        exe=root/"live";exe.write_bytes((W/"ix-live-delta").read_bytes());exe.chmod(0o700)
        previous=dt.native_unpack(root,dec,glyph,seed["banks.pack"],"seed")
        require(previous[0]==initial and sha(previous[-1])==MR_BANK and len(previous)==3)
        base=bank(g,[]);pool=[base,*previous];require(len(set(pool))==len(pool));cumulative=previous[-1]
        worker=str(pathlib.Path(lr.__file__).resolve());env=dict(os.environ,LIVE_BANK_COST="delta")
        for gen,d in enumerate(FILES,1):
            before=list(pool);cal=data[f"{d}-0.bin"]
            candidates=[calibrate(root,dec,glyph,g,b,cal,i) for i,b in enumerate(before)]
            k=min(range(len(candidates)),key=lambda i:(candidates[i]["cost"],i))
            starts={"adaptive":before[k],"cumulative":cumulative,"fresh":base}
            raw=cal[:FRAME]+data[f"{d}-1.bin"][:3*FRAME]+data[f"{d}-2.bin"][:3*FRAME]+data[f"{d}-3.bin"][:FRAME]
            require(len(raw)==8*FRAME);finals={}
            for arm in ARMS:
                name=f"{gen}-{d}-{arm}";dest=root/name;ini=root/"initial.bank";ini.write_bytes(starts[arm])
                z=subprocess.run([str(exe),"live-learn",str(glyph),str(ini),str(dest),worker,mode,"hybrid"],input=raw,capture_output=True,check=True,timeout=600,env=env)
                ws=z.stderr.splitlines();require(ws and ws[-1].startswith(b"LIVE_WORK|"));w={k:int(v) for k,v in rc.fields(ws[-1]).items()}
                paths=sorted(dest.glob("bank-*.bin"));blobs=[v.read_bytes() for v in paths];require(blobs[0]==starts[arm])
                arc=(dest/"stream.bin").read_bytes();pack=(dest/"banks.pack").read_bytes()
                final,rounds=lr.check_live(z.stdout.splitlines(),"hybrid",arc,raw,blobs)
                require(w["full_clones"]==(int(final["trials"]) if mode=="copy" else 0) and w["rollbacks"]==(int(final["trials"]) if mode=="bitmap" else 0))
                require(dt.reference(g,blobs)[0]==pack and dt.native_unpack(root,dec,glyph,pack,name+"-unpacked")==blobs)
                refs,_=pa.reference(g,blobs)
                eager,epochs,rec=lr.append_call(dec,["append-encode",str(glyph),"eager","continuous",str(dest/"schedule.bin"),*map(str,paths)],raw)
                require(eager==arc and rec["state_sha256"]==final["state_sha256"] and rec["initializations"]=="1")
                decoded,de,dr=lr.append_call(dec,["append-decode",str(glyph),"staged",*map(str,paths)],arc)
                expected=dict(rec);expected["phase"]="decode";require(decoded==raw and de==epochs and dr==expected)
                members={"ix":decoder,"glyph.bin":g,"stream.bin":arc,"banks.pack":pack}
                man={"name":name,"members":{k:sha(v) for k,v in members.items()},"receipt":rec,"epochs":epochs}
                members["MANIFEST.json"]=(json.dumps(man,sort_keys=True)+"\n").encode()
                f=out/f"{name}.tar";tarwrite(f,members)
                pos=81;last=0
                for _ in range(8):
                    n,k0,v=struct.unpack_from("<IBB",arc,pos);require(n==FRAME);pos+=6
                    cnt,last=struct.unpack_from("<II",arc,pos);require(cnt>0 and last>=4);pos+=40+last
                require(pos==len(arc))
                records[name]={"final":final,"rounds":rounds,"receipt":rec,"epochs":epochs,"prefix_maps":refs,
                  "bank_hashes":[sha(b) for b in blobs],"pack_sha256":sha(pack),"pack_bytes":len(pack),
                  "archive_bytes":len(arc),"archive_plus_pack":len(arc)+len(pack),"holdout_payload_bytes":last,
                  "package_bytes":f.stat().st_size,"package_sha256":sha(f.read_bytes()),"manifest_sha256":sha(members["MANIFEST.json"])}
                work[name]=w;finals[arm]=blobs[-1]
                if arm=="adaptive":
                    for b in blobs[1:]:
                        if b not in pool:pool.append(b)
            require(pool[:len(before)]==before)
            cumulative=finals["cumulative"]
            generations.append({"generation":gen,"source":d,"calibration_sha256":sha(cal),"candidates":candidates,
              "selected_index":k,"initial_hashes":{a:sha(b) for a,b in starts.items()},"final_hashes":{a:sha(b) for a,b in finals.items()},
              "pool_before":[sha(b) for b in before],"pool_after":[sha(b) for b in pool],"encoder_catalog_bytes":sum(map(len,pool)),
              "actual_trial_budgets":{a:[int(v["receipt"]["tested"]) for v in records[f"{gen}-{d}-{a}"]["rounds"]] for a in ARMS}})
        # Canonical inheritance capsule has no source samples, neural weights or predictor state.
        capsule={f"bank-{i:02}.bin":b for i,b in enumerate(pool)};capsule["cumulative.bank"]=cumulative;capsule["glyph.bin"]=g
        tarwrite(out/"INHERITANCE.tar",capsule)
        dump(out/"INHERITANCE.json",{"members":{k:sha(v) for k,v in capsule.items()},"sha256":sha((out/"INHERITANCE.tar").read_bytes())})
    gains={}
    for gen,d in enumerate(FILES,1):
        a=records[f"{gen}-{d}-adaptive"];gains[d]={}
        for other in ("cumulative","fresh"):
            b=records[f"{gen}-{d}-{other}"];gains[d][other]={k:b[k]-a[k] for k in ("archive_plus_pack","holdout_payload_bytes","package_bytes")}
    dump(out/"RANKING.json",{"scope":"THREE_SOURCE_ADAPTIVE_CANONICAL_INHERITANCE","runs":records,"generations":generations,"gains":gains,
      "input_sha256":q["sha256"],"decoder_sha256":sha(decoder),"source_intervals":q["rows"],"raw_bytes_per_run":8*FRAME,
      "calibration_roundtrips":sum(len(v["candidates"]) for v in generations),
      "canonical_history_retained":True,"old_source_bytes_in_capsule":0,"old_predictor_bytes_in_capsule":0,
      "holdout_used_for_selection":False,"predictor_restarts_between_sources":True,"within_source_initializations":1,
      "production_promotion":"NONE_AUTOMATIC"})
    dump(out/"COUNTS.json",{"mode":mode,"runs":work})
def play():
    p=pathlib.Path("result");r=json.loads((p/"RANKING.json").read_text());count=0
    c=json.loads((p/"INHERITANCE.json").read_text());items=read_tar(p/"INHERITANCE.tar",c["sha256"],c["members"])
    require([sha(items[k]) for k in sorted(items) if k.startswith("bank-")]==r["generations"][-1]["pool_after"])
    require(sha(items["cumulative.bank"])==r["generations"][-1]["final_hashes"]["cumulative"])
    for j,v in enumerate(r["generations"]):
        require(v["pool_after"][:len(v["pool_before"])]==v["pool_before"])
        if j:require(v["pool_before"]==r["generations"][j-1]["pool_after"] and v["initial_hashes"]["cumulative"]==r["generations"][j-1]["final_hashes"]["cumulative"])
        k=min(range(len(v["candidates"])),key=lambda i:(v["candidates"][i]["cost"],i))
        require(k==v["selected_index"] and v["initial_hashes"]["adaptive"]==v["pool_before"][k])
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for name,m in r["runs"].items():
            f=p/f"{name}.tar";require(sha(f.read_bytes())==m["package_sha256"] and f.stat().st_size==m["package_bytes"])
            items=dt.unpack_tar(f);mb=items.pop("MANIFEST.json");man=json.loads(mb)
            require(sha(mb)==m["manifest_sha256"] and man["name"]==name and set(items)==set(man["members"])=={"ix","glyph.bin","stream.bin","banks.pack"})
            require(all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==r["decoder_sha256"])
            require(man["receipt"]==m["receipt"] and man["epochs"]==m["epochs"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700);glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            require(sha(items["banks.pack"])==m["pack_sha256"])
            blobs=dt.native_unpack(root,exe,glyph,items["banks.pack"],name)
            require([sha(v) for v in blobs]==m["bank_hashes"] and pa.reference(items["glyph.bin"],blobs)[0]==m["prefix_maps"])
            paths=[str(v) for v in sorted((root/name).glob("bank-*.bin"))]
            raw,epochs,rec=lr.append_call(exe,["append-decode",str(glyph),"staged",*paths],items["stream.bin"])
            expected=dict(m["receipt"]);expected["phase"]="decode"
            require(len(raw)==r["raw_bytes_per_run"] and sha(raw)==m["final"]["raw_sha256"] and epochs==m["epochs"] and rec==expected)
            count+=1
    require(count==9);r.update(status="PASS",isolated_package_decodes=count,exact_segments=count*8,independent_receipt_match=True)
    dump(pathlib.Path("INHERITANCE-ACCEPT.json"),r);print("ADAPTIVE_INHERITANCE_ACCEPT|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare()
    elif sys.argv[1]=="run":run(sys.argv[2])
    elif sys.argv[1]=="play":play()
    else:raise SystemExit("unknown mode")
