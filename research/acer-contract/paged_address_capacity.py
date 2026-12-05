#!/usr/bin/env python3
"""Two 2048-symbol predictor pages; legacy per-bank format and local capacity
unchanged. Synthetic global-capacity stress and matched real-source overhead."""
import json,pathlib,struct,subprocess,sys,tempfile
import persistent_addresses as pa
import delta_bank_transport as dt
import recursive_continuous as rc
from transfer_learning import W,N,sha,digest,require,glyphs,tarwrite
from variable_external_learning import bank
CAP=4096
MAGIC=b"IXPG4096"
OLD_DECODER="360e72a681e89715b353db09347feaa445e7ea22003aa46febe40434a3ba64fc"
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def build():
    pa.build()
    s=(W/"ix-append.rs").read_text()
    marker="fn ix_run(enc:bool,"
    require(s.count(marker)==1)
    extra=pathlib.Path(__file__).with_name("ix_paged_predictor.rs").read_text()
    append=pathlib.Path(__file__).with_name("ix_append_address.rs").read_text()
    append=append.replace("APP_MAGIC","WIDE_MAGIC").replace("IXAPP001","IXPG4096").replace("AppendLibrary","WideLibrary").replace("append_run","wide_run").replace("IX_CAP","WIDE_CAP").replace("switch_new()?","WidePredictor::new()?")
    append=append.replace("global_ids={}|map_sha256={}|state_sha256={}|raw_sha256={}|bank_binding={}|decoder_seed_bytes=0","global_ids={}|map_sha256={}|state_sha256={}|raw_sha256={}|bank_binding={}|decoder_seed_bytes=0|high_symbols={}")
    append=append.replace("sha256(&lib.binding).hex());","sha256(&lib.binding).hex(),state.high);")
    s=s.replace(marker,extra+"\n"+append+"\n"+marker,1)
    marker='  "append-encode" if a.len()>=7=>'
    require(s.count(marker)==1)
    s=s.replace(marker,'''  "wide-selftest" if a.len()==3=>wide_selftest(),
  "wide-encode" if a.len()>=7=>{
    let eager=match a[3].as_str(){"eager"=>true,"staged"=>false,_=>return Err(bad())};
    let reset=match a[4].as_str(){"reset"=>true,"continuous"=>false,_=>return Err(bad())};
    wide_run(true,dict,&a[6..],eager,reset,Some(&a[5]))
  },
  "wide-decode" if a.len()>=5=>{
    let eager=match a[3].as_str(){"eager"=>true,"staged"=>false,_=>return Err(bad())};
    wide_run(false,dict,&a[4..],eager,false,None)
  },
'''+marker,1)
    (W/"ix-wide.rs").write_text(s)
def reference(g,blobs):
    exp=glyphs(g);ids={v:i for i,v in enumerate(exp)};maps=[];refs=[]
    for b in blobs:
        row=[]
        for v in rc.parse(g,b):
            if v not in ids:ids[v]=len(exp);exp.append(v)
            row.append(ids[v])
        require(len(exp)<=CAP and len(set(row))==len(row));maps.append(row)
        raw=b"".join(struct.pack("<I",len(v))+v for v in exp)
        raw+=b"".join(struct.pack("<I",len(m))+b"".join(struct.pack("<H",i) for i in m) for m in maps)
        refs.append({"global_ids":len(exp),"map_sha256":sha(raw)})
    return refs
def synthetic(g):
    exp=glyphs(g);seen=set(exp)
    # Disjoint left/right byte alphabets, no base merge on either direction.
    pairs=[(a,b) for a in range(128,192) for b in range(192,256)
           if bytes([a,b]) not in seen]
    require(len(pairs)>=3073)
    groups=[pairs[j*512:(j+1)*512] for j in range(6)]
    blobs=[bank(g,[])]+[bank(g,[p]) for p in groups]
    overflow=bank(g,[[pairs[3072]]])
    # Each selected two-byte expansion separated by ASCII space; require
    # the separator cannot merge with either byte in the frozen foundation.
    # A native decode also verifies the actual number of high IDs emitted.
    seq=[]
    for group in groups:
        v=b"".join(bytes([a,b,32]) for a,b in group)*9
        require(len(v)==13824)
        seq.append(v)
    raw=seq[0]+b"".join(seq)+seq[0]+seq[-1]
    schedule=[(len(seq[0]),0,1)]+[(len(v),j+1,j+2) for j,v in enumerate(seq)]+[(len(seq[0]),1,7),(len(seq[-1]),6,7)]
    require(sum(n for n,k,v in schedule)==len(raw))
    require(reference(g,blobs)[-1]["global_ids"]==CAP)
    return blobs,overflow,raw,schedule
def call(exe,args,raw):
    z=subprocess.run([str(exe),*args],input=raw,capture_output=True,check=True,timeout=300)
    lines=z.stderr.splitlines();require(lines[-1].startswith(b"APP_ACCEPT|") and all(x.startswith(b"APP_EPOCH|") for x in lines[:-1]))
    return z.stdout,[rc.fields(x) for x in lines[:-1]],rc.fields(lines[-1])
def check(epochs,r,refs,schedule,raw,wide):
    visible=0;count=0
    for j,(n,k,v) in enumerate(schedule):
        if v!=visible:
            x=epochs[count];ref=refs[v-1]
            require(int(x["segment"])==j and int(x["visible"])==v and int(x["global_ids"])==ref["global_ids"] and x["map_sha256"]==ref["map_sha256"])
            count+=1;visible=v
    require(count==len(epochs) and r["initializations"]=="1" and int(r["segments"])==len(schedule))
    require(r["raw_sha256"]==sha(raw) and int(r["global_ids"])==refs[-1]["global_ids"])
    if wide:require("high_symbols" in r)
def prepare():
    p=pathlib.Path("accepted");q=json.loads((p/"BUILD.json").read_text());m=q["arms"]["staged"]
    f=p/"staged.tar";require(sha(f.read_bytes())==m["package_sha256"])
    old=dt.unpack_tar(f);manifest=json.loads(old.pop("MANIFEST.json"))
    require(set(old)==set(manifest["members"]) and all(sha(v)==manifest["members"][k] for k,v in old.items()))
    require(sha(old["ix"])==OLD_DECODER and manifest["receipt"]==m["receipt"])
    g=old["glyph.bin"];blobs=[old[k] for k in pa.NAMES];new=(W/"ix-wide").read_bytes()
    out=pathlib.Path("packages");out.mkdir();records={};rejects=[]
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);exe=root/"wide";exe.write_bytes(new);exe.chmod(0o700)
        legacy=root/"old";legacy.write_bytes(old["ix"]);legacy.chmod(0o700)
        glyph=root/"glyph.bin";glyph.write_bytes(g)
        def paths(bs):
            result=[]
            for j,b in enumerate(bs):
                v=root/f"bank-{j:02}.bin";v.write_bytes(b);result.append(str(v))
            return result
        selftest=subprocess.run([str(exe),"wide-selftest",str(glyph)],capture_output=True,check=True,timeout=300)
        require(not selftest.stderr and selftest.stdout.startswith(b"WIDE_SELFTEST|"))
        test=rc.fields(selftest.stdout);require(test["status"]=="PASS" and test["symbols"]=="8192")
        raw,ep,r=call(legacy,["append-decode",str(glyph),"staged",*paths(blobs)],old["stream.bin"])
        require(len(raw)==6*N and sha(raw)==m["receipt"]["raw_sha256"])
        real_schedule=[(pa.BLOCK,k,v) for k,v in zip(pa.ROUTE,pa.VISIBLE)]
        syn,overflow,sraw,ss=synthetic(g)
        for name,bs,data,schedule,wide in (("real_legacy",blobs,raw,real_schedule,False),("real_wide",blobs,raw,real_schedule,True),("capacity_wide",syn,sraw,ss,True)):
            ps=paths(bs);refs=reference(g,bs);sc=root/"schedule";sc.write_bytes(b"".join(struct.pack("<IBB",*r) for r in schedule))
            cmd="wide" if wide else "append"
            binary=exe if wide else legacy
            arc,epochs,rec=call(binary,[cmd+"-encode",str(glyph),"staged","continuous",str(sc),*ps],data)
            check(epochs,rec,refs,schedule,data,wide)
            if name=="real_legacy":require(arc==old["stream.bin"] and rec==m["receipt"])
            if name=="real_wide":require(rec["high_symbols"]=="0")
            if name=="capacity_wide":
                require(int(rec["high_symbols"])>0 and int(rec["global_ids"])==4096)
                require([int(e["global_ids"]) for e in epochs]==[1024,1536,2048,2560,3072,3584,4096])
                eager,ee,er=call(binary,[cmd+"-encode",str(glyph),"eager","continuous",str(sc),*ps],data)
                require((eager,ee,er)==(arc,epochs,rec))
                # The old global capacity must reject the same bank sequence.
                def reject(label,args,b):
                    z=subprocess.run(args,input=b,capture_output=True,timeout=300)
                    require(z.returncode!=0 and not z.stdout);rejects.append(label)
                reject("legacy_capacity",[str(legacy),"append-encode",str(glyph),"eager","continuous",str(sc),*ps],data)
                extra=paths(bs+[overflow])
                reject("4097th_identity",[str(exe),"wide-encode",str(glyph),"eager","continuous",str(sc),*extra],data)
                for label,off in (("magic",0),("binding",17),("raw_sha",49)):
                    v=bytearray(arc);v[off]^=1
                    reject(label,[str(exe),"wide-decode",str(glyph),"staged",*ps],bytes(v))
                reject("truncated",[str(exe),"wide-decode",str(glyph),"staged",*ps],arc[:-1])
                reject("trailing",[str(exe),"wide-decode",str(glyph),"staged",*ps],arc+b"X")
            members={"ix":new if wide else old["ix"],"glyph.bin":g,"stream.bin":arc,
                **{f"bank-{i:02}.bin":b for i,b in enumerate(bs)}}
            man={"name":name,"members":{k:sha(v) for k,v in members.items()},"receipt":rec,"epochs":epochs}
            members["MANIFEST.json"]=(json.dumps(man,sort_keys=True)+"\n").encode()
            package=out/f"{name}.tar";tarwrite(package,members)
            records[name]={"package_sha256":sha(package.read_bytes()),"package_bytes":package.stat().st_size,
              "manifest_sha256":sha(members["MANIFEST.json"]),"archive_bytes":len(arc),"archive_sha256":sha(arc),
              "decoder_bytes":len(members["ix"]),"decoder_sha256":sha(members["ix"]),"bank_count":len(bs),
              "prefix_maps":refs,"receipt":rec,"epochs":epochs,"wide":wide}
    dump(out/"BUILD.json",{"scope":"PAGED_4096_GLOBAL_CAPACITY","arms":records,"selftest":test,"negative_controls":rejects,
      "synthetic_capacity_stress":True,"real_samples_reused":True,"legacy_format_unchanged":True,"local_bank_capacity":2048,"global_capacity":4096,
      "page_state_reference_matches":2,"dense_base_table_entries_legacy":2048**2,"dense_base_table_entries_paged":2*2048**2,
      "dense_base_table_entries_monolithic_4096":4096**2})
def play():
    p=pathlib.Path("packages");r=json.loads((p/"BUILD.json").read_text());count=0;segments=0
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for name,m in r["arms"].items():
            f=p/f"{name}.tar";require(sha(f.read_bytes())==m["package_sha256"] and f.stat().st_size==m["package_bytes"])
            items=dt.unpack_tar(f);mb=items.pop("MANIFEST.json");man=json.loads(mb)
            names=[f"bank-{i:02}.bin" for i in range(m["bank_count"])]
            require(sha(mb)==m["manifest_sha256"] and man["name"]==name and set(items)==set(man["members"])=={"ix","glyph.bin","stream.bin",*names})
            require(all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==m["decoder_sha256"])
            require(man["receipt"]==m["receipt"] and man["epochs"]==m["epochs"] and reference(items["glyph.bin"],[items[k] for k in names])==m["prefix_maps"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700);glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            paths=[]
            for k in names:
                v=root/k;v.write_bytes(items[k]);paths.append(str(v))
            expected=dict(m["receipt"]);expected["phase"]="decode"
            for mode in ("staged","eager"):
                raw,epochs,rec=call(exe,["wide-decode" if m["wide"] else "append-decode",str(glyph),mode,*paths],items["stream.bin"])
                require(sha(raw)==expected["raw_sha256"] and len(raw)==int(expected["raw_bytes"]) and rec==expected and epochs==m["epochs"])
                count+=1;segments+=int(rec["segments"])
    require(count==6 and len(r["negative_controls"])==7)
    r.update(status="PASS",isolated_stream_decodes=count,exact_segments=segments,
      real_archive_overhead=r["arms"]["real_wide"]["archive_bytes"]-r["arms"]["real_legacy"]["archive_bytes"],
      real_package_overhead=r["arms"]["real_wide"]["package_bytes"]-r["arms"]["real_legacy"]["package_bytes"],
      production_promotion="NONE_AUTOMATIC")
    dump(pathlib.Path("WIDE-ACCEPT.json"),r);print("PAGED_CAPACITY_ACCEPT|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    {"build":build,"prepare":prepare,"play":play}[sys.argv[1]]()
