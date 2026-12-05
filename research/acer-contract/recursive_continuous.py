#!/usr/bin/env python3
"""Integrate accepted variable-level banks with continuous native predictor.
Predetermined disjoint external corpus slices; no learning or route selection.
Matched arms use identical ordered global library, with a separate minimal
compact library arm to measure deployable package cost.
"""
import hashlib,json,pathlib,struct,subprocess,tempfile,tarfile,zipfile,sys
from transfer_learning import W,N,sha,digest,require,glyphs,read_tar,tarwrite
from variable_external_learning import build as build_variable,expand,bank
from silesia_frozen_transfer import CORPUS
HERE=pathlib.Path(__file__).resolve().parent
DOMAINS=("dickens","samba","nci")
OFFSETS={"dickens":(7*N,8*N),"samba":(6*N,7*N),"nci":(6*N,7*N)}
PINS={
 "dickens":("0611921df4b2bdea68f33cb836fc5eacef8be50c51a2e4da877cfabbd4896ee7","6baf08c472e8e7c1234d00156b725d30beb5237fb970488c3d145ed63df58744"),
 "samba":("ac4cc9d33ff13d22842bed810046b3dac86a5a4ad5fba6adb17824845b507527","cc07583592deec61de9308ddd33357e6684e837a631b8cb75c53c5731a8c4882"),
 "nci":("2df0d9d66759fa057afe03f2455ce207664b138e8c1b9619b37b4a3837ae477f","d19ed5cf398a58ab20fe465fa4a78cfef037c5fb90f5aa58781f5d9c9c1995f4")}
ARMS=("reset_full","continuous_full","reset_compact","continuous_compact","continuous_base","minimal_compact")
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True)+"\n")
def fields(s):return dict(x.split("=",1) for x in s.decode().strip().split("|")[1:])
def build():
    build_variable()
    s=(W/"ix-variable.rs").read_text()
    marker="fn ix_run(enc:bool,"
    require(s.count(marker)==1)
    prefix,tail=s.split(marker,1)
    extra=(HERE/"ix_continuous.rs").read_text().replace('b"IXCONT01"','b"IXCONT16"')
    # Reject excess input instead of accepting a truncated bounded read.
    old=' let mut input=Vec::new();io::stdin().take((SWITCH_LIMIT*13+100000) as u64).read_to_end(&mut input)?;'
    require(extra.count(old)==1)
    extra=extra.replace(old,old.replace('SWITCH_LIMIT*13+100000','SWITCH_LIMIT*13+100001')+'\n if input.len()>SWITCH_LIMIT*13+100000{return Err(bad());}')
    needle='  "discover-level" if a.len()==5=>'
    require(tail.count(needle)==1)
    tail=tail.replace(needle,'''  "stream-encode" if a.len()>=6=>{
    let reset=match a[3].as_str(){"reset"=>true,"continuous"=>false,_=>return Err(bad())};
    let lib=SwitchLibrary::load(&dict,&a[5..])?;switch_run(true,dict,lib,Some(reset),Some(&a[4]))
  },
  "stream-decode" if a.len()>=4=>{let lib=SwitchLibrary::load(&dict,&a[3..])?;switch_run(false,dict,lib,None,None)},
'''+needle,1)
    (W/"ix-recursive-continuous.rs").write_text(prefix+extra+"\n"+marker+tail)
def parse(g,b):
    require(b[:8]==b"ACERIX16" and b[8:40]==digest(g) and len(b)>=42)
    n=struct.unpack_from("<H",b,40)[0];require(n<=16 and len(b)>=42+2*n)
    counts=struct.unpack_from("<"+"H"*n,b,42)
    require(len(b)==42+2*n+4*sum(counts))
    pairs=list(struct.iter_unpack("<HH",b[42+2*n:]));pos=0;levels=[]
    for c in counts:levels.append(pairs[pos:pos+c]);pos+=c
    require(bank(g,levels)==b)
    return expand(g,levels)
def global_reference(g,blobs):
    lists=[parse(g,b) for b in blobs];base=glyphs(g)
    extras=sorted(set(x for e in lists for x in e[1024:])-set(base))
    all_exp=base+extras;require(len(all_exp)<=2048)
    idx={v:i for i,v in enumerate(all_exp)}
    maps=[[idx[x] for x in e] for e in lists]
    require(all(len(set(m))==len(m) for m in maps))
    collisions=sum(len({e[i] for e in lists if i<len(e)})>1 for i in range(1024,max(map(len,lists))))
    shared=sum(sum(x in e[1024:] for e in lists)>1 for x in extras)
    return {"global_ids":len(all_exp),"conflicting_local_ordinals":collisions,"shared_extra_expansions":shared,
            "canonical_map_sha256":sha(json.dumps(maps,separators=(",",":")).encode())}
def freeze():
    p=pathlib.Path("previous");c=json.loads((p/"CAPSULE.json").read_text())
    require(c["sha256"]=="7ff91359b477ffd31ba8c532784f1b0508c8f524c31d3734d08ecb9676252765")
    items=read_tar(p/"CAPSULE.tar",c["sha256"],c["members"]);g=items["glyph.bin"]
    members={"ix":(W/"ix-recursive-continuous").read_bytes(),"glyph.bin":g,"bank-00.bin":bank(g,[])}
    for j,d in enumerate(DOMAINS):
        for i,kind in ((1+j,"inherited"),(4+j,"compact")):
            b=pathlib.Path(f"ranked/{d}-{kind}.bank").read_bytes()
            require(sha(b)==PINS[d][0 if kind=="inherited" else 1]);parse(g,b)
            members[f"bank-{i:02}.bin"]=b
    full=[members[f"bank-{i:02}.bin"] for i in range(7)]
    ref=global_reference(g,full);require(ref["conflicting_local_ordinals"]>0 and ref["shared_extra_expansions"]>0)
    out=pathlib.Path("frozen");out.mkdir()
    tarwrite(out/"BANKS.tar",members)
    dump(out/"BANKS.json",{"sha256":sha((out/"BANKS.tar").read_bytes()),"members":{k:sha(v) for k,v in members.items()},"global_reference":ref})
def prepare():
    out=pathlib.Path("samples");out.mkdir();data={};rows=[]
    for d in DOMAINS:
        size,md5=CORPUS[d]
        with zipfile.ZipFile(pathlib.Path("corpus")/(d+".zip")) as z:
            matches=[x for x in z.infolist() if not x.is_dir() and pathlib.PurePosixPath(x.filename).name==d]
            require(len(matches)==1 and matches[0].file_size==size);b=z.read(matches[0])
        require(len(b)==size and hashlib.md5(b).hexdigest()==md5)
        previous=[0,N,2*N,3*N,4*N,size//2,size-N]
        intervals=sorted((i,i+N) for i in previous+list(OFFSETS[d]))
        require(all(a[1]<=b[0] for a,b in zip(intervals,intervals[1:])))
        for j,off in enumerate(OFFSETS[d]):
            raw=b[off:off+N];require(len(raw)==N);k=f"{d}-{j}.bin";data[k]=raw
            rows.append({"name":k,"offset":off,"source_sha256":sha(b),"source_md5":md5,"sha256":sha(raw)})
    require(len(data)==6 and len({sha(v) for v in data.values()})==6)
    tarwrite(out/"SAMPLES.tar",data)
    dump(out/"SAMPLES.json",{"sha256":sha((out/"SAMPLES.tar").read_bytes()),"members":{k:sha(v) for k,v in data.items()},"rows":rows})
def encode():
    f=pathlib.Path("frozen");p=json.loads((f/"BANKS.json").read_text());items=read_tar(f/"BANKS.tar",p["sha256"],p["members"])
    s=pathlib.Path("samples");q=json.loads((s/"SAMPLES.json").read_text());data=read_tar(s/"SAMPLES.tar",q["sha256"],q["members"])
    require(set(data)=={f"{d}-{j}.bin" for d in DOMAINS for j in range(2)})
    block=N//4;pieces=[];routes=[]
    for j in range(2):
        for off in range(0,N,block):
            for i,d in enumerate(DOMAINS):
                v=data[f"{d}-{j}.bin"][off:off+block];pieces.append(v);routes.append(i)
    raw=b"".join(pieces);require(len(raw)==6*N and len(routes)==24)
    out=pathlib.Path("packages");out.mkdir();report={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);g=items["glyph.bin"];glyph=root/"glyph.bin";glyph.write_bytes(g)
        exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
        for arm in ARMS:
            indices=[0,4,5,6] if arm=="minimal_compact" else list(range(7))
            blobs=[items[f"bank-{i:02}.bin"] for i in indices]
            ref=global_reference(g,blobs)
            members={"ix":items["ix"],"glyph.bin":g};paths=[]
            for j,b in enumerate(blobs):
                name=f"bank-{j:02}.bin";members[name]=b;path=root/name;path.write_bytes(b);paths.append(str(path))
            route=[0 if arm=="continuous_base" else (4+i if arm in ("reset_compact","continuous_compact") else 1+i) for i in routes]
            schedule=b"".join(struct.pack("<IB",block,k) for k in route)
            path=root/"schedule";path.write_bytes(schedule)
            mode="reset" if arm.startswith("reset") else "continuous"
            e=subprocess.run([str(exe),"stream-encode",str(glyph),mode,str(path),*paths],input=raw,capture_output=True,check=True,timeout=300)
            r=fields(e.stderr)
            require(int(r["global_ids"])==ref["global_ids"] and int(r["segments"])==24 and int(r["initializations"])==(24 if mode=="reset" else 1))
            require(r["raw_sha256"]==sha(raw) and int(r["switches"])==(0 if arm=="continuous_base" else 23))
            members["stream.bin"]=e.stdout
            # The manifest is physically included; no encoder state or route tool needed.
            manifest={"arm":arm,"members":{k:sha(v) for k,v in members.items()},"receipt":r,"global_reference":ref,
                      "schedule_sha256":sha(schedule),"route":route,"bank_count":len(blobs)}
            members["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True)+"\n").encode()
            path=out/f"{arm}.tar";tarwrite(path,members)
            report[arm]={"package_bytes":path.stat().st_size,"package_sha256":sha(path.read_bytes()),
                "archive_bytes":len(e.stdout),"archive_sha256":sha(e.stdout),"bank_bytes":sum(map(len,blobs)),
                "manifest_sha256":sha(members["MANIFEST.json"]),"receipt":r,"global_reference":ref,"schedule_sha256":sha(schedule)}
    require(report["reset_full"]["schedule_sha256"]==report["continuous_full"]["schedule_sha256"])
    require(report["reset_compact"]["schedule_sha256"]==report["continuous_compact"]["schedule_sha256"])
    dump(out/"BUILD.json",{"arms":report,"input_sha256":q["sha256"],"bank_capsule_sha256":p["sha256"],"source_rows":q["rows"],
      "raw_sha256":sha(raw),"raw_bytes":len(raw),"segments":24,"decoder_sha256":sha(items["ix"]),"decoder_bytes":len(items["ix"]),
      "routing":"PREDETERMINED_SOURCE_DOMAIN_NOT_ADAPTIVE","new_disjoint_slices":True})
def play():
    p=pathlib.Path("packages");r=json.loads((p/"BUILD.json").read_text());require(set(r["arms"])==set(ARMS))
    results={};rejects=[]
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for arm in ARMS:
            m=r["arms"][arm];path=p/f"{arm}.tar"
            require(path.stat().st_size==m["package_bytes"] and sha(path.read_bytes())==m["package_sha256"])
            with tarfile.open(path,"r:") as z:
                ms=z.getmembers();require(len({x.name for x in ms})==len(ms) and all(x.isfile() and 0<x.size<=16*N for x in ms))
                items={x.name:z.extractfile(x).read() for x in ms}
            b=items.pop("MANIFEST.json");require(sha(b)==m["manifest_sha256"]);man=json.loads(b)
            require(man["arm"]==arm and man["receipt"]==m["receipt"] and set(items)==set(man["members"]))
            require(all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==r["decoder_sha256"])
            names=[f"bank-{i:02}.bin" for i in range(man["bank_count"])]
            require(set(items)=={"ix","glyph.bin","stream.bin",*names})
            require(global_reference(items["glyph.bin"],[items[k] for k in names])==m["global_reference"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
            glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"]);paths=[]
            for name in names:
                f=root/name;f.write_bytes(items[name]);paths.append(str(f))
            args=[str(exe),"stream-decode",str(glyph),*paths];arc=items["stream.bin"]
            require(sha(arc)==m["archive_sha256"] and len(arc)==m["archive_bytes"])
            d=subprocess.run(args,input=arc,capture_output=True,check=True,timeout=300)
            expected=dict(m["receipt"]);expected["phase"]="decode"
            require(fields(d.stderr)==expected and len(d.stdout)==r["raw_bytes"] and sha(d.stdout)==r["raw_sha256"])
            results[arm]={**m,"exact":True}
            if arm=="continuous_compact":
                def reject(label,cmd,v):
                    z=subprocess.run(cmd,input=v,capture_output=True,timeout=300)
                    require(z.returncode!=0 and not z.stdout);rejects.append(label)
                for label,off in (("magic",0),("library_binding",17),("raw_digest",49),("frame_digest",94)):
                    v=bytearray(arc);v[off]^=1;reject(label,args,bytes(v))
                v=bytearray(arc);v[85]=255;reject("route",args,bytes(v))
                reject("bank_order",args[:3]+paths[::-1],arc)
                reject("truncated",args,arc[:-1]);reject("trailing",args,arc+b"X")
    require(len(rejects)==8)
    gain=lambda a,b,k:results[a][k]-results[b][k]
    out={"status":"PASS","scope":"RECURSIVE_CATALOG_CONTINUOUS_STATE_EXTERNAL_SLICES","arms":results,
       "raw_bytes_per_arm":r["raw_bytes"],"raw_sha256":r["raw_sha256"],"exact_stream_replays":len(results),
       "exact_segments":len(results)*r["segments"],"negative_controls":rejects,"decoder_bytes":r["decoder_bytes"],
       "full_continuity_archive_gain":gain("reset_full","continuous_full","archive_bytes"),
       "compact_continuity_archive_gain":gain("reset_compact","continuous_compact","archive_bytes"),
       "matched_compaction_archive_gain":gain("continuous_full","continuous_compact","archive_bytes"),
       "minimal_compact_package_gain":gain("continuous_full","minimal_compact","package_bytes"),
       "minimal_compact_changes_global_ids":True,"no_learning":True,"no_adaptive_route_claim":True,
       "old_catalogs_unchanged":True,"range_frame_restarts_retained":True,"promotion":"NONE_AUTOMATIC"}
    dump(pathlib.Path("RECURSIVE-CONT-ACCEPT.json"),out)
    print("RECURSIVE_CONT_ACCEPT|"+json.dumps(out,sort_keys=True),flush=True)
if __name__=="__main__":
    {"build":build,"freeze":freeze,"prepare":prepare,"encode":encode,"play":play}[sys.argv[1]]()
