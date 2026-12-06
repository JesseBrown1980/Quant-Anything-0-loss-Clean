#!/usr/bin/env python3
"""Two-page transactional trial parity on authenticated PR93 packages.
Compare fixed schedules and matched two-route selection. All decoder bytes
are charged; package playback uses the unmodified PR93 wide decoder."""
import json,pathlib,struct,subprocess,sys,tempfile
import paged_address_capacity as pc
import delta_bank_transport as dt
import recursive_continuous as rc
from transfer_learning import W,sha,require,tarwrite
PINS={"capacity_wide":"ab1f7f22d121524831822949b0865b0c191366908cf6b2738fc957ccda373800",
      "real_wide":"c271a746036bfa198d07bde96026a665293cf2144fa7b7dbe3fd7086e5c07f60"}
DEC="546fd63e4dcfc25b6f531c9990446f1786909fd06f83893d6a64394297867e93"
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def build():
    pc.build();s=(W/"ix-wide.rs").read_text()
    def change(a,b):
        nonlocal s
        require(s.count(a)==1);s=s.replace(a,b,1)
    for name in ("Prior","Learner","IxLearner","WidePredictor"):
        marker="struct "+name+"{";change(marker,"#[derive(Clone)]\n"+marker)
    journal=pathlib.Path(__file__).with_name("ix_bitmap_probe.rs").read_text().split("fn ix_bitmap_trial(",1)[0]
    extra=pathlib.Path(__file__).with_name("ix_paged_transaction.rs").read_text()
    marker="fn ix_run(enc:bool,"
    change(marker,journal+"\n"+extra+"\n"+marker)
    marker='  "wide-selftest" if a.len()==3=>'
    change(marker,'''  "wide-tx-test" if a.len()==3=>wide_trial_selftest(),
  "wide-probe" if a.len()>=7=>wide_probe(dict,&a[3],&a[4],&a[5],&a[6..]),
'''+marker)
    (W/"ix-wide-tx.rs").write_text(s)
def schedule(arc):
    require(arc[:8]==b"IXPG4096" and arc[8]==0);pos=81;plan=[];frames=[]
    for _ in range(struct.unpack_from("<I",arc,9)[0]):
        n,k,v=struct.unpack_from("<IBB",arc,pos);pos+=6;plan.append((n,k,v))
        payloads=[]
        for _ in range((n+65519)//65520):
            count,size=struct.unpack_from("<II",arc,pos);require(count>0 and size>=4)
            payload=arc[pos+40:pos+40+size];require(len(payload)==size);pos+=40+size
            payloads.append(payload)
        frames.append(payloads)
    require(pos==len(arc));return plan,frames
def run(mode):
    require(mode in ("copy","bitmap"))
    source=pathlib.Path("accepted");b=json.loads((source/"BUILD.json").read_text())
    out=pathlib.Path("result");out.mkdir();records={};work={};tests=None
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);exe=root/"tx";exe.write_bytes((W/"ix-wide-tx").read_bytes());exe.chmod(0o700)
        for domain,pin in PINS.items():
            p=source/f"{domain}.tar";require(sha(p.read_bytes())==pin==b["arms"][domain]["package_sha256"])
            items=dt.unpack_tar(p);man=json.loads(items.pop("MANIFEST.json"));require(set(items)==set(man["members"]))
            require(all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==DEC)
            dec=root/"ix";dec.write_bytes(items["ix"]);dec.chmod(0o700)
            glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            names=sorted(k for k in items if k.startswith("bank-"));paths=[]
            for k in names:
                f=root/k;f.write_bytes(items[k]);paths.append(str(f))
            refs=pc.reference(items["glyph.bin"],[items[k] for k in names])
            original=items["stream.bin"];plan,_=schedule(original)
            raw,epochs,rec=pc.call(dec,["wide-decode",str(glyph),"staged",*paths],original)
            expected=dict(man["receipt"]);expected["phase"]="decode";require(rec==expected and epochs==man["epochs"] and sha(raw)==rec["raw_sha256"])
            if tests is None:
                z=subprocess.run([str(exe),"wide-tx-test",str(glyph)],capture_output=True,check=True,timeout=600)
                require(not z.stderr);tests=[rc.fields(x) for x in z.stdout.splitlines()]
                require(len(tests)==8 and all(v["status"]=="PASS" for v in tests) and int(tests[5]["page0"])>0 and int(tests[5]["page1"])>0 and int(tests[5]["routing"])>0)
            for policy in ("fixed","select"):
                name=f"{domain}-{policy}";sc=root/"schedule";sc.write_bytes(b"".join(struct.pack("<IBB",*r) for r in plan))
                z=subprocess.run([str(exe),"wide-probe",str(glyph),mode,policy,str(sc),*paths],input=raw,capture_output=True,check=True,timeout=1800)
                require(z.stderr.startswith(b"WIDE_WORK|"));w={k:int(v) for k,v in rc.fields(z.stderr).items()}
                lines=z.stdout.splitlines();require(lines[-1].startswith(b"WIDE_FINAL|"));final=rc.fields(lines[-1]);rows=[];trials=[]
                for line in lines[:-1]:
                    if line.startswith(b"WIDE_TRIAL|"):trials.append(rc.fields(line));continue
                    require(line.startswith(b"WIDE_COMMIT|"));r=rc.fields(line);i=len(rows);n,k,v=plan[i]
                    require(int(r["segment"])==i and int(r["visible"])==v and r["map_sha256"]==refs[v-1]["map_sha256"])
                    require([int(x["route"]) for x in trials]==sorted({0,k}) and all(int(x["segment"])==i for x in trials))
                    winner=next(x for x in trials if int(x["route"])==k) if policy=="fixed" else min(trials,key=lambda x:(int(x["cost"]),int(x["route"])))
                    require(all(winner[x]==r[x] for x in ("route","cost","after")))
                    rows.append({"commit":r,"trials":trials,"winner":winner});trials=[]
                require(len(rows)==len(plan) and not trials and final["raw_sha256"]==sha(raw) and final["initializations"]=="1")
                calls=sum(len(v["trials"]) for v in rows);require(calls==int(final["calls"]))
                require(w["clones"]==(calls if mode=="copy" else 0) and w["rollbacks"]==(calls if mode=="bitmap" else 0))
                if mode=="bitmap" and domain=="capacity_wide":require(w["page0"]>0 and w["page1"]>0 and w["routing"]>0)
                chosen=[(n,int(r["commit"]["route"]),v) for (n,k,v),r in zip(plan,rows)]
                sc.write_bytes(b"".join(struct.pack("<IBB",*r) for r in chosen))
                arc,ep,receipt=pc.call(dec,["wide-encode",str(glyph),"staged","continuous",str(sc),*paths],raw)
                require(receipt["state_sha256"]==final["state_sha256"] and receipt["high_symbols"]==final["high_symbols"] and receipt["global_ids"]==final["global_ids"])
                p2,frames=schedule(arc);require(p2==chosen)
                for r,ps in zip(rows,frames):
                    require(r["winner"]["digests"]==",".join(map(sha,ps)) and int(r["winner"]["cost"])==sum(map(len,ps)))
                if policy=="fixed":require(arc==original and receipt==man["receipt"] and ep==man["epochs"])
                decoded,de,dr=pc.call(dec,["wide-decode",str(glyph),"staged",*paths],arc)
                expected=dict(receipt);expected["phase"]="decode";require(decoded==raw and de==ep and dr==expected)
                members={**items,"stream.bin":arc};manifest={"name":name,"members":{k:sha(v) for k,v in members.items()},"receipt":receipt,"epochs":ep}
                members["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True)+"\n").encode()
                f=out/f"{name}.tar";tarwrite(f,members)
                records[name]={"receipt":receipt,"epochs":ep,"rows":rows,"final":final,"archive_bytes":len(arc),"package_bytes":f.stat().st_size,
                  "package_sha256":sha(f.read_bytes()),"manifest_sha256":sha(members["MANIFEST.json"]),"bank_hashes":[sha(items[k]) for k in names],"prefix_maps":refs}
                work[name]=w
    require(len(records)==4)
    dump(out/"RANKING.json",{"scope":"TWO_PAGE_TRANSACTION_PARITY","runs":records,"selftests":tests,"decoder_sha256":DEC,
      "logical_trials":sum(int(v["final"]["calls"]) for v in records.values()),
      "candidate_frame_digests":sum(len(x["digests"].split(",")) for v in records.values() for r in v["rows"] for x in r["trials"]),
      "fixed_archive_matches":2,"real_source_reused":True,"synthetic_capacity_reused":True,"selection_scope":"FOUNDATION_OR_PREASSIGNED_ROUTE",
      "neural_discovery":False,"promotion":"NONE_AUTOMATIC"})
    dump(out/"COUNTS.json",{"mode":mode,"runs":work})
def play():
    p=pathlib.Path("result");r=json.loads((p/"RANKING.json").read_text());count=0;segments=0
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for name,m in r["runs"].items():
            f=p/f"{name}.tar";require(sha(f.read_bytes())==m["package_sha256"] and f.stat().st_size==m["package_bytes"])
            items=dt.unpack_tar(f);mb=items.pop("MANIFEST.json");man=json.loads(mb)
            require(sha(mb)==m["manifest_sha256"] and man["name"]==name and set(items)==set(man["members"]))
            require(all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==DEC)
            require(man["receipt"]==m["receipt"] and man["epochs"]==m["epochs"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700);glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            names=sorted(k for k in items if k.startswith("bank-"));require([sha(items[k]) for k in names]==m["bank_hashes"])
            require(pc.reference(items["glyph.bin"],[items[k] for k in names])==m["prefix_maps"])
            paths=[]
            for k in names:
                v=root/k;v.write_bytes(items[k]);paths.append(str(v))
            raw,epochs,rec=pc.call(exe,["wide-decode",str(glyph),"staged",*paths],items["stream.bin"])
            expected=dict(m["receipt"]);expected["phase"]="decode"
            require(sha(raw)==expected["raw_sha256"] and len(raw)==int(expected["raw_bytes"]) and rec==expected and epochs==m["epochs"])
            count+=1;segments+=int(rec["segments"])
    require(count==4);r.update(status="PASS",isolated_package_decodes=count,exact_segments=segments,independent_receipt_match=True,
      archive_gain={d:r["runs"][d+"-fixed"]["archive_bytes"]-r["runs"][d+"-select"]["archive_bytes"] for d in PINS})
    dump(pathlib.Path("WIDE-TX-ACCEPT.json"),r);print("WIDE_TX_ACCEPT|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="build":build()
    elif sys.argv[1]=="run":run(sys.argv[2])
    elif sys.argv[1]=="play":play()
    else:raise SystemExit("unknown mode")
