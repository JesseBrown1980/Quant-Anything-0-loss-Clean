#!/usr/bin/env python3
"""Prefix-only selection and shared native catalog loading.
Same library binding and predictor across all arms. No holdout oracle,
no learning and no change to the accepted IXCONT16 wire format.
"""
import hashlib,json,os,pathlib,struct,subprocess,sys,tarfile,tempfile,time,zipfile
import recursive_continuous as rc
from transfer_learning import W,N,sha,require,read_tar,tarwrite,measure
from silesia_frozen_transfer import CORPUS
ARMS={"base":(0,), "full":(0,1,2,3), "compact":(0,4,5,6), "all":tuple(range(7))}
FILES=("reymont","ooffice","xml")
BLOCK=250000
PROBE=16384
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def build():
    rc.build()
    s=(W/"ix-recursive-continuous.rs").read_text()
    def change(a,b):
        nonlocal s
        require(s.count(a)==1);s=s.replace(a,b,1)
    change("struct IxBank {", """struct IxLoadCache {
 pairs:HashMap<(Vec<u8>,Vec<u8>),Vec<u8>>, misses:usize,hits:usize
}
impl IxLoadCache{
 fn new()->Self{Self{pairs:HashMap::new(),misses:0,hits:0}}
 fn compose(&mut self,a:&[u8],b:&[u8])->Vec<u8>{
  let key=(a.to_vec(),b.to_vec());
  if let Some(v)=self.pairs.get(&key){self.hits+=1;return v.clone();}
  let mut v=a.to_vec();v.extend_from_slice(b);self.misses+=1;
  self.pairs.insert(key,v.clone());v
 }
}
struct IxBank {""")
    change(' fn load(dict:&GlyphDict,path:&str)->io::Result<Self>{\n  let b=std::fs::read(path)?;',
           ' fn load(dict:&GlyphDict,path:&str)->io::Result<Self>{Self::load_inner(dict,path,None)}\n fn load_inner(dict:&GlyphDict,path:&str,mut cache:Option<&mut IxLoadCache>)->io::Result<Self>{\n  let b=std::fs::read(path)?;')
    change('    let mut v=exp[usize::from(a)].clone();v.extend_from_slice(&exp[usize::from(z)]);',
           '''    let v=if let Some(c)=cache.as_deref_mut(){c.compose(&exp[usize::from(a)],&exp[usize::from(z)])}
    else{let mut v=exp[usize::from(a)].clone();v.extend_from_slice(&exp[usize::from(z)]);v};''')
    change('  for path in paths{let b=IxBank::load(dict,path)?;binding.extend(b.hash);banks.push(b);}',
           '''  let shared=std::env::var_os("IX_SHARED_LOAD").is_some();let mut cache=IxLoadCache::new();let mut direct=0;
  for path in paths{
   let b=if shared{IxBank::load_inner(dict,path,Some(&mut cache))?}else{IxBank::load(dict,path)?};
   direct+=b.exp.len()-dict.exp.len();binding.extend(b.hash);banks.push(b);
  }
  if shared&&cache.misses+cache.hits!=direct{return Err(bad());}
  eprintln!("IX_LOAD|shared={}|concatenations={}|hits={}|definitions={}",u8::from(shared),if shared{cache.misses}else{direct},cache.hits,direct);''')
    (W/"ix-selective.rs").write_text(s)
def freeze():
    p=pathlib.Path("accepted");c=json.loads((p/"BANKS.json").read_text())
    items=read_tar(p/"BANKS.tar",c["sha256"],c["members"]);g=items["glyph.bin"]
    require(len(items["ix"])==461288 and items["bank-00.bin"]==rc.bank(g,[]))
    for j,d in enumerate(rc.DOMAINS):
        for k,i in enumerate((j+1,j+4)):
            require(sha(items[f"bank-{i:02}.bin"])==rc.PINS[d][k])
    ref=rc.global_reference(g,[items[f"bank-{i:02}.bin"] for i in range(7)])
    require(ref==c["global_reference"])
    items["ix"]=(W/"ix-selective").read_bytes()
    out=pathlib.Path("frozen");out.mkdir();tarwrite(out/"BANKS.tar",items)
    dump(out/"BANKS.json",{"sha256":sha((out/"BANKS.tar").read_bytes()),"members":{k:sha(v) for k,v in items.items()},
      "global_reference":ref,"parent_sha256":c["sha256"]})
def prepare():
    out=pathlib.Path("samples");out.mkdir();data={};rows=[]
    for name in FILES:
        size,md5=CORPUS[name]
        with zipfile.ZipFile(pathlib.Path("corpus")/(name+".zip")) as z:
            m=[v for v in z.infolist() if not v.is_dir() and pathlib.PurePosixPath(v.filename).name==name]
            require(len(m)==1 and m[0].file_size==size);raw=z.read(m[0])
        require(len(raw)==size and hashlib.md5(raw).hexdigest()==md5)
        offsets=[N,size-N];intervals=sorted((v,v+N) for v in [0,size//2,*offsets])
        require(all(a[1]<=b[0] for a,b in zip(intervals,intervals[1:])))
        for j,off in enumerate(offsets):
            b=raw[off:off+N];require(len(b)==N);k=f"{name}-{j}.bin";data[k]=b
            rows.append({"name":k,"offset":off,"sha256":sha(b),"source_sha256":sha(raw),"source_md5":md5})
    require(len({sha(b) for b in data.values()})==6)
    tarwrite(out/"SAMPLES.tar",data)
    dump(out/"SAMPLES.json",{"sha256":sha((out/"SAMPLES.tar").read_bytes()),"members":{k:sha(v) for k,v in data.items()},"rows":rows})
def invoke(args,raw,shared):
    env=dict(os.environ);env.pop("IX_SHARED_LOAD",None)
    if shared:env["IX_SHARED_LOAD"]="1"
    start=time.monotonic_ns()
    p=subprocess.run(args,input=raw,capture_output=True,check=True,timeout=300,env=env)
    elapsed=time.monotonic_ns()-start
    lines=p.stderr.splitlines();require(len(lines)==2 and lines[0].startswith(b"IX_LOAD|") and lines[1].startswith(b"IX_CONT|"))
    load,receipt=map(rc.fields,lines)
    require(load["shared"]==str(int(shared)))
    require(int(load["concatenations"])+int(load["hits"])==int(load["definitions"]))
    return p.stdout,load,receipt,elapsed
def encode():
    f=pathlib.Path("frozen");p=json.loads((f/"BANKS.json").read_text());items=read_tar(f/"BANKS.tar",p["sha256"],p["members"])
    s=pathlib.Path("samples");q=json.loads((s/"SAMPLES.json").read_text());data=read_tar(s/"SAMPLES.tar",q["sha256"],q["members"])
    require(set(data)=={f"{d}-{j}.bin" for d in FILES for j in range(2)})
    pieces=[data[f"{d}-{j}.bin"][off:off+BLOCK] for j in range(2) for off in range(0,N,BLOCK) for d in FILES]
    raw=b"".join(pieces);require(len(pieces)==24 and len(raw)==6*N)
    out=pathlib.Path("packages");out.mkdir();report={};timings={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);g=items["glyph.bin"];glyph=root/"glyph.bin";glyph.write_bytes(g)
        exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
        paths=[];blobs=[]
        for i in range(7):
            name=f"bank-{i:02}.bin";b=items[name];blobs.append(b);path=root/name;path.write_bytes(b);paths.append(str(path))
        ref=rc.global_reference(g,blobs);require(ref==p["global_reference"])
        probes=[];start=time.monotonic_ns()
        for b in pieces:
            prefix=b[:PROBE];scores=[]
            for bank in blobs:
                cost,h=measure(root,bank,prefix)
                scores.append({"archive_bytes":cost-len(bank),"archive_sha256":h})
            probes.append({"prefix_sha256":sha(prefix),"scores":scores})
        probe_ns=time.monotonic_ns()-start
        for arm,allowed in ARMS.items():
            route=[min(allowed,key=lambda i:(r["scores"][i]["archive_bytes"],i)) for r in probes]
            schedule=b"".join(struct.pack("<IB",BLOCK,i) for i in route);sp=root/"schedule";sp.write_bytes(schedule)
            args=[str(exe),"stream-encode",str(glyph),"continuous",str(sp),*paths]
            a,dl,dr,dt=invoke(args,raw,False);b,sl,sr,st=invoke(args,raw,True)
            require(a==b and dr==sr and dr["raw_sha256"]==sha(raw) and int(dr["segments"])==24 and dr["initializations"]=="1")
            require(int(dl["hits"])==0 and int(sl["hits"])>0 and int(dl["definitions"])==int(sl["definitions"]))
            members={**items,"stream.bin":a}
            man={"arm":arm,"members":{k:sha(v) for k,v in members.items()},"route":route,
                 "receipt":dr,"direct_load":dl,"shared_load":sl,"schedule_sha256":sha(schedule)}
            members["MANIFEST.json"]=(json.dumps(man,sort_keys=True)+"\n").encode()
            path=out/f"{arm}.tar";tarwrite(path,members)
            report[arm]={"package_bytes":path.stat().st_size,"package_sha256":sha(path.read_bytes()),
                "archive_bytes":len(a),"archive_sha256":sha(a),"manifest_sha256":sha(members["MANIFEST.json"]),
                "route":route,"receipt":dr,"direct_load":dl,"shared_load":sl}
            timings[arm]={"direct_encode_ns":dt,"shared_encode_ns":st}
    dump(out/"BUILD.json",{"arms":report,"raw_sha256":sha(raw),"raw_bytes":len(raw),"input_sha256":q["sha256"],
       "bank_capsule_sha256":p["sha256"],"decoder_sha256":sha(items["ix"]),"decoder_bytes":len(items["ix"]),
       "probe_bytes":PROBE,"probe_exact_replays":168,"probes":probes,"source_rows":q["rows"],
       "routing":"PREFIX_ONLY_RESET_PROBE_CONTINUOUS_PLAY","global_reference":ref})
    dump(out/"TIMING.json",{"probe_total_ns":probe_ns,"encode":timings,"scope":"SINGLE_RUN_ORDERED_WALL_TIME_NOT_SPEED_CERTIFICATE"})
def play():
    p=pathlib.Path("packages");r=json.loads((p/"BUILD.json").read_text());require(set(r["arms"])==set(ARMS))
    require(len(r["probes"])==24 and all(len(v["scores"])==7 for v in r["probes"]))
    results={};timing={};rejects=[]
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for arm,allowed in ARMS.items():
            m=r["arms"][arm];path=p/f"{arm}.tar"
            require(path.stat().st_size==m["package_bytes"] and sha(path.read_bytes())==m["package_sha256"])
            with tarfile.open(path,"r:") as z:
                ms=z.getmembers();require(len(ms)==11 and len({x.name for x in ms})==11 and all(x.isfile() and 0<x.size<=16*N for x in ms))
                items={x.name:z.extractfile(x).read() for x in ms}
            b=items.pop("MANIFEST.json");require(sha(b)==m["manifest_sha256"]);man=json.loads(b)
            require(man["arm"]==arm and set(items)==set(man["members"]) and all(sha(v)==man["members"][k] for k,v in items.items()))
            names=[f"bank-{i:02}.bin" for i in range(7)]
            require(set(items)=={"ix","glyph.bin","stream.bin",*names} and sha(items["ix"])==r["decoder_sha256"])
            require(rc.global_reference(items["glyph.bin"],[items[k] for k in names])==r["global_reference"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
            glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"]);paths=[]
            for n in names:
                f=root/n;f.write_bytes(items[n]);paths.append(str(f))
            arc=items["stream.bin"];require(sha(arc)==m["archive_sha256"] and len(arc)==m["archive_bytes"])
            args=[str(exe),"stream-decode",str(glyph),*paths]
            a,dl,dr,dt=invoke(args,arc,False);b,sl,sr,st=invoke(args,arc,True)
            expected=dict(m["receipt"]);expected["phase"]="decode"
            require(a==b and len(a)==r["raw_bytes"] and sha(a)==r["raw_sha256"] and dr==sr==expected)
            require(dl==m["direct_load"] and sl==m["shared_load"])
            require(all(sha(a[j*BLOCK:j*BLOCK+PROBE])==v["prefix_sha256"] for j,v in enumerate(r["probes"])))
            route=[min(allowed,key=lambda i:(v["scores"][i]["archive_bytes"],i)) for v in r["probes"]]
            require(route==man["route"]==m["route"])
            require(sha(b"".join(struct.pack("<IB",BLOCK,i) for i in route))==man["schedule_sha256"])
            results[arm]={**m,"exact":True};timing[arm]={"direct_decode_ns":dt,"shared_decode_ns":st}
            if arm=="all":
                env=dict(os.environ,IX_SHARED_LOAD="1")
                for label,v in (("bad_magic",b"X"+arc[1:]),("truncated",arc[:-1]),("trailing",arc+b"X")):
                    z=subprocess.run(args,input=v,capture_output=True,timeout=300,env=env)
                    require(z.returncode!=0 and not z.stdout);rejects.append(label)
                z=subprocess.run(args[:3]+paths[::-1],input=arc,capture_output=True,timeout=300,env=env)
                require(z.returncode!=0 and not z.stdout);rejects.append("bank_order")
    require(len(rejects)==4)
    out={"status":"PASS","scope":"PREFIX_SELECTIVE_ACTIVATION_AND_SHARED_NATIVE_LOADING","arms":results,
      "raw_bytes_per_arm":r["raw_bytes"],"exact_stream_decodes":8,"exact_segment_decodes":192,
      "byte_identical_direct_shared_encodes":4,"probe_exact_replays":168,"negative_controls":rejects,
      "decoder_bytes":r["decoder_bytes"],"same_global_library":True,"new_silesia_slices":True,
      "archive_gain_vs_base":{a:results["base"]["archive_bytes"]-v["archive_bytes"] for a,v in results.items()},
      "package_gain_vs_base":{a:results["base"]["package_bytes"]-v["package_bytes"] for a,v in results.items()},
      "routing":"PREFIX_ONLY_INCLUDES_PREFIX_IN_FINAL_STREAM_NOT_BLIND_HOLDOUT",
      "no_learning":True,"promotion":"NONE_AUTOMATIC"}
    dump(pathlib.Path("SELECTIVE-ACCEPT.json"),out);dump(pathlib.Path("PLAY-TIMING.json"),timing)
    print("SELECTIVE_ACCEPT|"+json.dumps(out,sort_keys=True),flush=True)
if __name__=="__main__":
    {"build":build,"freeze":freeze,"prepare":prepare,"encode":encode,"play":play}[sys.argv[1]]()
