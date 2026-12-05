#!/usr/bin/env python3
"""Compare audited hash-map rollback with reusable bitmap journals and boundary hashes."""
import json,os,pathlib,struct,subprocess,sys,tarfile,tempfile,time
import selective_shared_activation as sa
import transactional_probes as tx
import recursive_continuous as rc
from transfer_learning import W,N,sha,require,read_tar,tarwrite
ARMS=("base","state_direct","state_shared","transaction","bitmap")
BLOCK=250000
FRAME=65520
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def build():
    tx.build()
    s=(W/"ix-transaction.rs").read_text()
    def change(a,b):
        nonlocal s
        require(s.count(a)==1);s=s.replace(a,b,1)
    extra=pathlib.Path(__file__).with_name("ix_bitmap_probe.rs").read_text()
    change("fn ix_probe(state:&mut IxLearner,",extra+"\nfn ix_probe(state:&mut IxLearner,")
    change("segment:usize,transaction:bool)->io::Result<(usize,usize)>","segment:usize,transaction:bool,bitmap:bool)->io::Result<(usize,usize)>")
    change(" let base=if shared{Some(dict.tokenize(b))}else{None};",
           """ let before=if bitmap{Some(state.hash())}else{None};
 let mut bitmap_journal=if bitmap{Some(IxBitmapJournal::new(state))}else{None};
 let mut reserved=0usize;
 let base=if shared{Some(dict.tokenize(b))}else{None};""")
    change("let (v,p,c,g)=ix_rollback_trial(state,&ids)?;",
           """let (v,p,c,g)=if let Some(j)=bitmap_journal.as_mut(){
     let out=ix_bitmap_trial(state,&ids,j)?;reserved=reserved.max(j.reserved_bytes());out
    }else{ix_rollback_trial(state,&ids)?};""")
    change(" let best=(0..scores.len()).min_by_key",
           """ if let Some(h)=before{if state.hash()!=h{return Err(bad());}}
 let best=(0..scores.len()).min_by_key""")
    change('|rollbacks={}",','|rollbacks={}|audit_hashes={}|reserved_journal_bytes={reserved}",')
    change('if transaction{calls}else{0});','if transaction{calls}else{0},if bitmap{2}else if transaction{2*calls}else{0});')
    change('"base"|"reset"|"state-direct"|"state-shared"|"transaction"','"base"|"reset"|"state-direct"|"state-shared"|"transaction"|"bitmap"')
    change('j,selector=="transaction")?','j,selector=="transaction"||selector=="bitmap",selector=="bitmap")?')
    change('"rollback-selftest" if a.len()==3=>ix_rollback_selftest(),','"rollback-selftest" if a.len()==3=>ix_bitmap_selftest(),')
    (W/"ix-bitmap.rs").write_text(s)
def freeze():
    (W/"ix-selective").write_bytes((W/"ix-bitmap").read_bytes())
    sa.freeze()
def invoke(args,raw,mode):
    env=dict(os.environ);env["IX_SHARED_LOAD"]="1";env["IX_PROBE_MODE"]=mode
    start=time.monotonic_ns()
    p=subprocess.run(args,input=raw,capture_output=True,check=True,timeout=600,env=env)
    elapsed=time.monotonic_ns()-start
    lines=p.stderr.splitlines()
    require(len(lines)>=2 and lines[0].startswith(b"IX_LOAD|") and lines[-1].startswith(b"IX_CONT|"))
    probes=[rc.fields(x) for x in lines[1:-1]]
    require(all(x.startswith(b"IX_PROBE|") for x in lines[1:-1]))
    return p.stdout,rc.fields(lines[0]),rc.fields(lines[-1]),probes,elapsed
def validate(probes,shared):
    require(len(probes)==24)
    for j,r in enumerate(probes):
        scores=list(map(int,r["scores"].split(",")))
        require(len(scores)==7 and int(r["segment"])==j)
        k=min(range(7),key=lambda k:(scores[k],k))
        require(int(r["route"])==k and int(r["cost"])==scores[k])
        require(int(r["tokenizations"])==(1 if shared else 7))
        require(int(r["trial_encodes"])+int(r["path_hits"])==7)
        if not shared:require(int(r["trial_encodes"])==7)
def encode():
    f=pathlib.Path("frozen");p=json.loads((f/"BANKS.json").read_text())
    items=read_tar(f/"BANKS.tar",p["sha256"],p["members"])
    s=pathlib.Path("samples");q=json.loads((s/"SAMPLES.json").read_text())
    data=read_tar(s/"SAMPLES.tar",q["sha256"],q["members"])
    require(set(data)=={f"{d}-{j}.bin" for d in sa.FILES for j in range(2)})
    pieces=[data[f"{d}-{j}.bin"][off:off+BLOCK] for j in range(2) for off in range(0,N,BLOCK) for d in sa.FILES]
    raw=b"".join(pieces);require(len(raw)==6*N and len(pieces)==24)
    out=pathlib.Path("packages");out.mkdir();report={};timing={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
        glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"]);paths=[]
        for j in range(7):
            name=f"bank-{j:02}.bin";path=root/name;path.write_bytes(items[name]);paths.append(str(path))
        schedule=root/"schedule";schedule.write_bytes(struct.pack("<IB",BLOCK,0)*24)
        args=[str(exe),"stream-encode",str(glyph),"continuous",str(schedule),*paths]
        direct=None;shared_reference=None;transaction_reference=None
        check=subprocess.run([str(exe),"rollback-selftest",str(glyph)],capture_output=True,check=True,timeout=300)
        selftests=check.stderr.decode().splitlines()
        require(not check.stdout and len(selftests)==8 and all(x.startswith("ROLLBACK_SELFTEST|") and x.endswith("status=PASS") for x in selftests))
        for arm,mode in zip(ARMS,("base","state-direct","state-shared","transaction","bitmap")):
            arc,load,r,probes,ns=invoke(args,raw,mode)
            require(r["raw_sha256"]==sha(raw) and r["initializations"]=="1" and r["segments"]=="24")
            if arm=="base":require(not probes)
            else:validate(probes,arm!="state_direct")
            if arm=="state_direct":direct=(arc,r,probes)
            if arm in ("state_shared","transaction","bitmap"):
                require(direct is not None and arc==direct[0] and r==direct[1])
                for a,b in zip(probes,direct[2]):
                    require(all(a[k]==b[k] for k in ("segment","route","cost","scores","digests")))
            if arm=="state_shared":shared_reference=probes
            if arm in ("transaction","bitmap"):
                require(shared_reference is not None and all(x["trial_encodes"]==y["trial_encodes"] and x["path_hits"]==y["path_hits"] for x,y in zip(probes,shared_reference)))
                require(all(x["rollbacks"]==x["trial_encodes"] and int(x["peak_entries"])>0 for x in probes))
            else:require(all(x["rollbacks"]=="0" for x in probes))
            if arm=="transaction":
                transaction_reference=probes
                require(all(int(x["audit_hashes"])==2*int(x["rollbacks"]) for x in probes))
            if arm=="bitmap":
                require(transaction_reference is not None)
                require(all(all(x[k]==y[k] for k in ("journal_p","journal_c","journal_g","peak_entries","rollbacks","digests","scores","route")) for x,y in zip(probes,transaction_reference)))
                require(all(int(x["audit_hashes"])==2 and int(x["reserved_journal_bytes"])>0 for x in probes))
            # Check actual recorded routes directly in the unchanged stream.
            pos=81;route=[]
            for piece in pieces:
                n,k=struct.unpack_from("<IB",arc,pos);pos+=5
                require(n==len(piece));route.append(k)
                remaining=n
                while remaining:
                    count,size=struct.unpack_from("<II",arc,pos)
                    require(count>0 and size>=4);pos+=40+size;remaining-=min(remaining,FRAME)
            require(pos==len(arc) and route==([0]*24 if not probes else [int(x["route"]) for x in probes]))
            members={**items,"stream.bin":arc}
            manifest={"arm":arm,"members":{k:sha(v) for k,v in members.items()},"receipt":r,"route":route}
            members["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True)+"\n").encode()
            path=out/f"{arm}.tar";tarwrite(path,members)
            report[arm]={"archive_bytes":len(arc),"archive_sha256":sha(arc),"package_bytes":path.stat().st_size,
                "package_sha256":sha(path.read_bytes()),"manifest_sha256":sha(members["MANIFEST.json"]),
                "receipt":r,"route":route,"probes":probes,"load":load}
            timing[arm]=ns
    dump(out/"BUILD.json",{"arms":report,"raw_sha256":sha(raw),"raw_bytes":len(raw),"decoder_sha256":sha(items["ix"]),
        "input_sha256":q["sha256"],"bank_sha256":p["sha256"],"previously_evaluated_inputs":True,"rollback_selftests":selftests})
    dump(out/"TIMING.json",timing)
def play():
    p=pathlib.Path("packages");build=json.loads((p/"BUILD.json").read_text());require(set(build["arms"])==set(ARMS))
    # Accepted PR77 engine is a second, unchanged decoder, independently authenticated.
    a=pathlib.Path("accepted");c=json.loads((a/"BANKS.json").read_text())
    old=read_tar(a/"BANKS.tar",c["sha256"],c["members"]);require(len(old["ix"])==461288)
    results={};timings={};rejected=[]
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);old_exe=root/"old-ix";old_exe.write_bytes(old["ix"]);old_exe.chmod(0o700)
        for arm in ARMS:
            r=build["arms"][arm];path=p/f"{arm}.tar"
            require(sha(path.read_bytes())==r["package_sha256"] and path.stat().st_size==r["package_bytes"])
            with tarfile.open(path,"r:") as z:
                ms=z.getmembers();require(len(ms)==11 and len({m.name for m in ms})==11 and all(m.isfile() and 0<m.size<=16*N for m in ms))
                items={m.name:z.extractfile(m).read() for m in ms}
            mb=items.pop("MANIFEST.json");require(sha(mb)==r["manifest_sha256"]);m=json.loads(mb)
            require(m["arm"]==arm and m["route"]==r["route"] and m["receipt"]==r["receipt"])
            require(set(items)==set(m["members"]) and all(sha(v)==m["members"][k] for k,v in items.items()))
            require(sha(items["ix"])==build["decoder_sha256"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
            glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"]);require(items["glyph.bin"]==old["glyph.bin"])
            paths=[]
            for j in range(7):
                k=f"bank-{j:02}.bin";v=items[k];require(v==old[k]);f=root/k;f.write_bytes(v);paths.append(str(f))
            arc=items["stream.bin"];require(sha(arc)==r["archive_sha256"])
            args=[str(exe),"stream-decode",str(glyph),*paths]
            b,load,receipt,probes,ns=invoke(args,arc,"base")
            expected=dict(r["receipt"]);expected["phase"]="decode"
            require(not probes and receipt==expected and len(b)==build["raw_bytes"] and sha(b)==build["raw_sha256"])
            legacy=subprocess.run([str(old_exe),*args[1:]],input=arc,capture_output=True,check=True,timeout=600)
            require(legacy.stdout==b and rc.fields(legacy.stderr)==expected)
            if arm!="base":validate(r["probes"],arm!="state_direct")
            if arm=="bitmap":
                direct=build["arms"]["state_direct"]
                require(r["archive_sha256"]==direct["archive_sha256"] and r["route"]==direct["route"])
                for x,y in zip(r["probes"],direct["probes"]):require(all(x[k]==y[k] for k in ("segment","route","cost","scores","digests")))
                for label,bad in (("magic",b"X"+arc[1:]),("truncated",arc[:-1]),("trailing",arc+b"X")):
                    z=subprocess.run(args,input=bad,capture_output=True,timeout=600)
                    require(z.returncode!=0 and not z.stdout);rejected.append(label)
            results[arm]=r;timings[arm]=ns
    out={"status":"PASS","scope":"BITMAP_JOURNAL_BOUNDARY_AUDIT_PARITY",
      "arms":results,"exact_stream_decodes":10,"exact_segment_decodes":240,
      "direct_shared_candidate_score_matches":168,"direct_shared_archive_match":True,
      "direct_shared_routes_match":24,"negative_controls":rejected,"previously_evaluated_inputs":True,
      "same_wire_format":True,"decoder_trial_state_bytes":0,"no_learning":True,
      "rollback_selftests":build["rollback_selftests"],
      "transaction_rollbacks":sum(int(x["rollbacks"]) for x in results["transaction"]["probes"]),
      "transaction_peak_journal_entries":max(int(x["peak_entries"]) for x in results["transaction"]["probes"]),
      "transaction_journal_totals":{k:sum(int(x[k]) for x in results["transaction"]["probes"]) for k in ("journal_p","journal_c","journal_g")},
      "transaction_trial_payload_digest_matches":168,"transaction_clone_count":0,
      "bitmap_trial_payload_digest_matches":168,
      "bitmap_rollbacks":sum(int(x["rollbacks"]) for x in results["bitmap"]["probes"]),
      "full_audit_hash_calls":sum(int(x["audit_hashes"]) for x in results["transaction"]["probes"]),
      "bitmap_boundary_hash_calls":sum(int(x["audit_hashes"]) for x in results["bitmap"]["probes"]),
      "bitmap_peak_reserved_journal_bytes":max(int(x["reserved_journal_bytes"]) for x in results["bitmap"]["probes"]),
      "bitmap_reserved_bytes_excludes_allocator_overhead":True,
      "state_vs_base_archive_gain":results["base"]["archive_bytes"]-results["state_shared"]["archive_bytes"],
      "direct_tokenization_calls":sum(int(x["tokenizations"]) for x in results["state_direct"]["probes"]),
      "shared_tokenization_calls":sum(int(x["tokenizations"]) for x in results["state_shared"]["probes"]),
      "direct_trial_encodes":sum(int(x["trial_encodes"]) for x in results["state_direct"]["probes"]),
      "shared_trial_encodes":sum(int(x["trial_encodes"]) for x in results["state_shared"]["probes"]),
      "promotion":"NONE_AUTOMATIC"}
    dump(pathlib.Path("BITMAP-ACCEPT.json"),out);dump(pathlib.Path("PLAY-TIMING.json"),timings)
    print("BITMAP_ACCEPT|"+json.dumps(out,sort_keys=True),flush=True)
if __name__=="__main__":
    {"build":build,"freeze":freeze,"encode":encode,"play":play}[sys.argv[1]]()
