#!/usr/bin/env python3
"""Verify stable addresses under sequential bank admission, with a frozen
eager reference and independent package-only replay. No learned predictor
state is stored. Prior IXCONT16 format is unchanged."""
import json,pathlib,struct,subprocess,sys,tempfile,tarfile
import recursive_continuous as rc
from transfer_learning import W,N,sha,digest,require,read_tar,tarwrite,glyphs
PINS=("1ac871aa6a7bcbae18531015641734417781c3e427020c3830ae220b147f0cf3",
      "23a7e9fc10c8ef1e2ca508b33d0ccb677b83853e2e2411452368c29bbd70765e",
      "532a03c1205038d709c4e8eb5caa7feb48112fb2f7aff851394ede3f01cdcc59")
NAMES=[f"bank-{i:02}.bin" for i in range(10)]
VISIBLE=[1]*4+[2]*4+[3]*4+[4]*4+[7]*4+[10]*4
ROUTE=[0,0,0,0,1,0,1,0,2,1,0,2,3,2,1,0,4,5,6,1,7,8,9,1]
BLOCK=250000
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True)+"\n")
def build():
    rc.build()
    s=(W/"ix-recursive-continuous.rs").read_text()
    marker="fn ix_run(enc:bool,"
    require(s.count(marker)==1)
    s=s.replace(marker,pathlib.Path(__file__).with_name("ix_append_address.rs").read_text()+"\n"+marker,1)
    marker='  "stream-encode" if a.len()>=6=>'
    require(s.count(marker)==1)
    s=s.replace(marker,'''  "append-encode" if a.len()>=7=>{
    let eager=match a[3].as_str(){"eager"=>true,"staged"=>false,_=>return Err(bad())};
    let reset=match a[4].as_str(){"reset"=>true,"continuous"=>false,_=>return Err(bad())};
    append_run(true,dict,&a[6..],eager,reset,Some(&a[5]))
  },
  "append-decode" if a.len()>=5=>{
    let eager=match a[3].as_str(){"eager"=>true,"staged"=>false,_=>return Err(bad())};
    append_run(false,dict,&a[4..],eager,false,None)
  },
'''+marker,1)
    (W/"ix-append.rs").write_text(s)
def reference(g,blobs):
    exp=glyphs(g);require(len(exp)==1024 and len(set(exp))==1024)
    ids={b:i for i,b in enumerate(exp)};maps=[];refs=[];churn=0;old_sorted={}
    for b in blobs:
        row=[]
        for v in rc.parse(g,b):
            if v not in ids:ids[v]=len(exp);exp.append(v)
            row.append(ids[v])
        require(len(exp)<=2048 and len(set(row))==len(row));maps.append(row)
        raw=b"".join(struct.pack("<I",len(v))+v for v in exp)
        raw+=b"".join(struct.pack("<I",len(m))+b"".join(struct.pack("<H",i) for i in m) for m in maps)
        refs.append({"global_ids":len(exp),"map_sha256":sha(raw)})
        lex={v:1024+i for i,v in enumerate(sorted(exp[1024:]))}
        churn+=sum(lex[v]!=i for v,i in old_sorted.items());old_sorted=lex
    return refs,churn
def freeze():
    p=pathlib.Path("accepted");c=json.loads((p/"BANKS.json").read_text())
    old=read_tar(p/"BANKS.tar",c["sha256"],c["members"]);g=old["glyph.bin"]
    require(len(old["ix"])==461288 and rc.global_reference(g,[old[k] for k in NAMES[:7]])==c["global_reference"])
    for j,d in enumerate(rc.DOMAINS):
        require(sha(old[NAMES[j+1]])==rc.PINS[d][0] and sha(old[NAMES[j+4]])==rc.PINS[d][1])
    items={"glyph.bin":g,"ix":(W/"ix-append").read_bytes(),**{k:old[k] for k in NAMES[:7]}}
    for j,d in enumerate(("mr","sao","x-ray")):
        b=(pathlib.Path("ranked")/f"{d}-frequency.bank").read_bytes();require(sha(b)==PINS[j]);items[NAMES[j+7]]=b
    ref,churn=reference(g,[items[k] for k in NAMES]);require(churn>0)
    require(ref[9]["global_ids"]>ref[0]["global_ids"])
    out=pathlib.Path("frozen");out.mkdir();tarwrite(out/"BANKS.tar",items)
    dump(out/"BANKS.json",{"sha256":sha((out/"BANKS.tar").read_bytes()),"members":{k:sha(v) for k,v in items.items()},
       "prefix_maps":ref,"lexicographic_reassignment_events":churn})
def invoke(args,raw):
    p=subprocess.run(args,input=raw,capture_output=True,check=True,timeout=300)
    lines=p.stderr.splitlines();require(len(lines)==7 and all(v.startswith(b"APP_EPOCH|") for v in lines[:-1]) and lines[-1].startswith(b"APP_ACCEPT|"))
    return p.stdout,[rc.fields(v) for v in lines[:-1]],rc.fields(lines[-1])
def validate(epochs,receipt,refs,reset):
    for j,r in enumerate(epochs):
        i=j*4;v=VISIBLE[i];ref=refs[v-1]
        require(int(r["segment"])==i and int(r["visible"])==v and int(r["global_ids"])==ref["global_ids"] and r["map_sha256"]==ref["map_sha256"])
    require(receipt["segments"]=="24" and receipt["frames"]=="96" and receipt["epochs"]=="6" and int(receipt["initializations"])==(6 if reset else 1))
    require(int(receipt["global_ids"])==refs[-1]["global_ids"] and receipt["map_sha256"]==refs[-1]["map_sha256"])
    require(int(receipt["extra_symbols"])>0 and receipt["decoder_seed_bytes"]=="0")
def encode():
    f=pathlib.Path("frozen");p=json.loads((f/"BANKS.json").read_text())
    items=read_tar(f/"BANKS.tar",p["sha256"],p["members"])
    g=items["glyph.bin"];refs,churn=reference(g,[items[k] for k in NAMES])
    require(refs==p["prefix_maps"] and churn==p["lexicographic_reassignment_events"])
    s=pathlib.Path("samples");q=json.loads((s/"SAMPLES.json").read_text());data=read_tar(s/"SAMPLES.tar",q["sha256"],q["members"])
    require(set(data)=={f"{d}-{j}.bin" for d in rc.DOMAINS for j in range(2)})
    raw=b"".join(data[f"{d}-{j}.bin"][off:off+BLOCK] for j in range(2) for off in range(0,N,BLOCK) for d in rc.DOMAINS)
    require(len(raw)==6*N)
    out=pathlib.Path("packages");out.mkdir();report={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
        glyph=root/"glyph.bin";glyph.write_bytes(g);paths=[]
        for k in NAMES:
            v=root/k;v.write_bytes(items[k]);paths.append(str(v))
        schedule=root/"schedule";schedule.write_bytes(b"".join(struct.pack("<IBB",BLOCK,k,v) for k,v in zip(ROUTE,VISIBLE)))
        prior=None
        for arm,mode,reset in (("staged","staged",False),("eager","eager",False),("reset","staged",True)):
            args=[str(exe),"append-encode",str(glyph),mode,"reset" if reset else "continuous",str(schedule),*paths]
            arc,epochs,r=invoke(args,raw);validate(epochs,r,refs,reset)
            require(r["raw_sha256"]==sha(raw) and arc[:8]==b"IXAPP001")
            require(arc[17:49]==digest(digest(g)+b"".join(digest(items[k]) for k in NAMES)))
            if arm=="staged":prior=(arc,epochs,r)
            if arm=="eager":require((arc,epochs,r)==prior)
            members={**items,"stream.bin":arc};manifest={"arm":arm,"members":{k:sha(v) for k,v in members.items()},"receipt":r,"epochs":epochs}
            members["MANIFEST.json"]=(json.dumps(manifest,sort_keys=True)+"\n").encode()
            path=out/f"{arm}.tar";tarwrite(path,members)
            report[arm]={"archive_sha256":sha(arc),"archive_bytes":len(arc),"package_sha256":sha(path.read_bytes()),"package_bytes":path.stat().st_size,
                         "manifest_sha256":sha(members["MANIFEST.json"]),"receipt":r,"epochs":epochs}
    dump(out/"BUILD.json",{"arms":report,"raw_sha256":sha(raw),"raw_bytes":len(raw),"prefix_maps":refs,"lexicographic_reassignment_events":churn,
      "decoder_sha256":sha(items["ix"]),"input_sha256":q["sha256"],"bank_capsule_sha256":p["sha256"]})
def play():
    p=pathlib.Path("packages");r=json.loads((p/"BUILD.json").read_text());require(set(r["arms"])=={"staged","eager","reset"})
    rejects=[];replays=0
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        for arm,m in r["arms"].items():
            path=p/f"{arm}.tar";require(sha(path.read_bytes())==m["package_sha256"] and path.stat().st_size==m["package_bytes"])
            with tarfile.open(path,"r:") as z:
                ms=z.getmembers();require(len(ms)==14 and len({v.name for v in ms})==14 and all(v.isfile() and 0<v.size<=16*N for v in ms))
                items={v.name:z.extractfile(v).read() for v in ms}
            mb=items.pop("MANIFEST.json");require(sha(mb)==m["manifest_sha256"]);man=json.loads(mb)
            require(man["arm"]==arm and set(items)==set(man["members"])=={"ix","glyph.bin","stream.bin",*NAMES})
            require(all(sha(v)==man["members"][k] for k,v in items.items()) and sha(items["ix"])==r["decoder_sha256"])
            require(man["receipt"]==m["receipt"] and man["epochs"]==m["epochs"])
            refs,churn=reference(items["glyph.bin"],[items[k] for k in NAMES]);require(refs==r["prefix_maps"] and churn==r["lexicographic_reassignment_events"])
            exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700);glyph=root/"glyph.bin";glyph.write_bytes(items["glyph.bin"])
            paths=[]
            for k in NAMES:
                v=root/k;v.write_bytes(items[k]);paths.append(str(v))
            arc=items["stream.bin"];require(sha(arc)==m["archive_sha256"])
            expected=dict(m["receipt"]);expected["phase"]="decode"
            for mode in ("staged","eager"):
                args=[str(exe),"append-decode",str(glyph),mode,*paths]
                raw,epochs,rec=invoke(args,arc);validate(epochs,rec,refs,arm=="reset")
                require(epochs==m["epochs"] and rec==expected and len(raw)==r["raw_bytes"] and sha(raw)==r["raw_sha256"]);replays+=1
            if arm=="staged":
                args=[str(exe),"append-decode",str(glyph),"staged",*paths]
                def reject(label,cmd,b):
                    v=subprocess.run(cmd,input=b,capture_output=True,timeout=300)
                    require(v.returncode!=0 and not v.stdout);rejects.append(label)
                for label,off,value in (("magic",0,0),("binding",17,arc[17]^1),("future_route",85,9),("zero_visibility",86,0),("bad_digest",49,arc[49]^1)):
                    b=bytearray(arc);b[off]=value;reject(label,args,bytes(b))
                reject("reordered_banks",args[:4]+paths[::-1],arc)
                reject("missing_bank",args[:-1],arc)
                reject("truncation",args,arc[:-1]);reject("trailing",args,arc+b"X")
    require(replays==6 and len(rejects)==9)
    require(r["arms"]["staged"]["archive_sha256"]==r["arms"]["eager"]["archive_sha256"] and r["arms"]["staged"]["receipt"]==r["arms"]["eager"]["receipt"])
    out={"status":"PASS","scope":"APPEND_ONLY_GLOBAL_ADDRESSES_STAGED_VS_EAGER","arms":r["arms"],
       "prefix_maps":r["prefix_maps"],"lexicographic_reassignment_events":r["lexicographic_reassignment_events"],
       "exact_stream_decodes":replays,"exact_segment_decodes":24*replays,"epoch_map_matches_per_decode":6,
       "negative_controls":rejects,"persistent_ids_reassigned":0,"predictor_initializations_continuous":1,
       "predictor_initializations_reset":6,"new_format":"IXAPP001","legacy_format_unchanged":True,
       "future_bank_files_present_but_staged_parse_deferred":True,"source_samples_reused":True,
       "online_discovery":False,"promotion":"NONE_AUTOMATIC"}
    dump(pathlib.Path("APPEND-ACCEPT.json"),out);print("APPEND_ADDRESS_ACCEPT|"+json.dumps(out,sort_keys=True),flush=True)
if __name__=="__main__":
    {"build":build,"freeze":freeze,"encode":encode,"play":play}[sys.argv[1]]()
