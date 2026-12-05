#!/usr/bin/env python3
"""Controlled PR75 rerun: permit novel pairs from any existing level. Same inputs, inherited banks and budget. Previously measured holdout is not a new blind test."""
import json,pathlib,struct,subprocess,tempfile,sys,zipfile,hashlib
from transfer_learning import W,N,sha,digest,require,glyphs,measure,read_tar,tarwrite
from third_level_composition import discover
from dependency_compaction import evaluate as compact_evaluate
from silesia_frozen_transfer import CORPUS
HERE=pathlib.Path(__file__).resolve().parent
PINS={"dickens":("wiki","c3b593164bdd8b6f06d735e7f7ea2013f0d9ea7453d2201f92453d5d0afe4e18"),
      "samba":("code","07d2da3a2862bfe939ad6681dadbf558d17ebfcc30ccc1309f3f25f8bbeeeaed"),
      "nci":("table","39ae2801006c6f110df493b5f5beb0d35e0d954235b3f9304389537018e98dbf")}
ARMS=("inherited","cold")
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True)+"\n")
def build():
    source=(W/"ix.rs").read_text()
    marker="// Experimental IX-060 vocabulary/catalog/chain adapter, not live office code."
    require(source.count(marker)==1)
    prefix,s=source.split(marker,1)
    marker="fn ix_run(enc:bool,"
    require(s.count(marker)==1)
    tail=marker+s.split(marker,1)[1]
    extra=(HERE/"ix_discover_pairs.rs").read_text().replace("fn ix_discover(dict:&mut GlyphDict,path:&str)","fn ix_discover_level(dict:&mut GlyphDict,path:&str,bank:&IxBank)").replace("dict.tokenize(frame)","bank.tokenize(dict,frame)").replace("dict.exp[","bank.exp[")
    old='  "train" if a.len()==6=>ix_train(&mut dict,&std::fs::read(&a[3])?,&a[4],&a[5]),'
    require(tail.count(old)==1)
    tail=tail.replace(old,'  "discover-level" if a.len()==5=>{let bank=IxBank::load(&dict,&a[4])?;ix_discover_level(&mut dict,&a[3],&bank)},')
    (W/"ix-variable.rs").write_text(prefix+(HERE/"ix_variable_levels.rs").read_text()+"\n"+extra+"\n"+tail)
def expand(g,levels):
    exp=glyphs(g);require(len(exp)==1024 and len(set(exp))==1024)
    seen=set(exp)
    require(len(levels)<=16 and sum(map(len,levels))<=1024)
    for layer in levels:
        require(1<=len(layer)<=512)
        bound=len(exp)
        for a,b in layer:
            require(0<=a<bound and 0<=b<bound)
            v=exp[a]+exp[b];require(len(v)<=160 and v not in seen)
            exp.append(v);seen.add(v)
    return exp
def bank(g,levels):
    expand(g,levels)
    return b"ACERIX16"+digest(g)+struct.pack("<H",len(levels))+b"".join(struct.pack("<H",len(x)) for x in levels)+b"".join(struct.pack("<HH",*p) for x in levels for p in x)
def migrate(g,b):
    require(b[:8]==b"ACERIX03" and b[8:40]==digest(g) and len(b)>=46)
    counts=struct.unpack_from("<HHH",b,40)
    require(len(b)==46+4*sum(counts))
    pairs=list(struct.iter_unpack("<HH",b[46:]));pos=0;levels=[]
    for n in counts:
        if n:levels.append(pairs[pos:pos+n])
        pos+=n
    require(pos==len(pairs));expand(g,levels)
    return levels
def prepare():
    out=pathlib.Path("new-input");out.mkdir()
    data={};rows=[]
    for name in PINS:
        size,md5=CORPUS[name]
        with zipfile.ZipFile(pathlib.Path("corpus")/(name+".zip")) as z:
            matches=[x for x in z.infolist() if not x.is_dir() and pathlib.PurePosixPath(x.filename).name==name]
            require(len(matches)==1 and matches[0].file_size==size)
            b=z.read(matches[0])
        require(len(b)==size and hashlib.md5(b).hexdigest()==md5)
        offsets=[N,2*N,3*N,4*N,size-N]
        # None overlap the original Silesia test's prefix or midpoint.
        intervals=[(0,N),(size//2,size//2+N)]+[(x,x+N) for x in offsets]
        require(all(a[1]<=b[0] for a,b in zip(sorted(intervals),sorted(intervals)[1:])))
        for j,off in enumerate(offsets):
            v=b[off:off+N];require(len(v)==N)
            k=f"{name}-{j}.bin";data[k]=v
            rows.append({"name":k,"offset":off,"sha256":sha(v),"source_sha256":sha(b),"source_md5":md5})
    require(len(data)==15 and len({sha(b) for b in data.values()})==15)
    tarwrite(out/"INPUT.tar",data)
    dump(out/"INPUT.json",{"sha256":sha((out/"INPUT.tar").read_bytes()),"members":{k:sha(v) for k,v in data.items()},"rows":rows})
def selftest(root,g):
    exp=glyphs(g);seen=set(exp)
    # Construct a 17-byte sequence with no adjacent base merge.
    seq=[128]
    for _ in range(16):
        seq.append(next(x for x in range(128,256) if x not in seq and bytes([seq[-1],x]) not in seen and bytes(seq+[x]) not in seen))
    raw=bytes(seq);levels=[];checks=[]
    for depth in range(17):
        b=bank(g,levels)
        cost,h=measure(root,b,raw)
        rows,dh=discover(root,g,b,raw)
        if depth<16:
            a=seq[0] if depth==0 else 1024+depth-1
            z=seq[depth+1]
            require(any((x,y)==(a,z) for x,y,n in rows))
            levels=levels+[[(a,z)]]
        else:require(not rows)
        checks.append({"levels":depth,"archive_sha256":h,"discovery_sha256":dh,"cost":cost})
    bad=[]
    valid=bank(g,levels)
    malformed={"depth":valid[:40]+struct.pack("<H",17)+valid[42:],
               "trailing":valid+b"X","truncated":valid[:-1],
               "empty_level":b"ACERIX16"+digest(g)+struct.pack("<HH",1,0),
               "forward_reference":b"ACERIX16"+digest(g)+struct.pack("<HHHH",1,1,1024,0),
               "duplicate_expansion":b"ACERIX16"+digest(g)+struct.pack("<HHHHHHH",2,1,1,seq[0],seq[1],seq[0],seq[1]),
               "wrong_dictionary":valid[:8]+bytes(32)+valid[40:]}
    for k,b in malformed.items():
        p=root/"bad.bank";p.write_bytes(b)
        x=subprocess.run([str(root/"ix"),"encode",str(root/"glyph.bin"),str(p)],input=raw,capture_output=True,timeout=60)
        require(x.returncode!=0 and not x.stdout);bad.append(k)
    return checks,bad
def pool(root,g,levels,cal,tried):
    b=bank(g,levels);exp=expand(g,levels);seen=set(exp)
    rows,h=discover(root,g,b,cal)
    eligible=[]
    for a,z,n in rows:
        require(0<=a<len(exp) and 0<=z<len(exp) and n>0)
        if n>=8 and (a,z) not in tried and exp[a]+exp[z] not in seen and len(exp[a])+len(exp[z])<=160:
            eligible.append(((a,z),n))
    return eligible,h
def run():
    c=json.loads(pathlib.Path("previous/CAPSULE.json").read_text())
    require(c["sha256"]=="7ff91359b477ffd31ba8c532784f1b0508c8f524c31d3734d08ecb9676252765")
    items=read_tar(pathlib.Path("previous/CAPSULE.tar"),c["sha256"],c["members"]);g=items["glyph.bin"]
    q=json.loads(pathlib.Path("new-input/INPUT.json").read_text())
    data=read_tar(pathlib.Path("new-input/INPUT.tar"),q["sha256"],q["members"])
    require(q["sha256"]=="02fb125887c587952b4c2401934c51f2016ef6eaf09a11c5c9b3f1861f9856e6")
    require(set(data)=={f"{d}-{j}.bin" for d in PINS for j in range(5)})
    out=pathlib.Path("result");out.mkdir();result={};exact=0;total_trials=0;compaction_exact=0
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);(root/"glyph.bin").write_bytes(g)
        exe=root/"ix";exe.write_bytes((W/"ix-variable").read_bytes());exe.chmod(0o700)
        tests,negative=selftest(root,g);exact+=len(tests)
        for name,(domain,pin) in PINS.items():
            old=pathlib.Path(f"ranked/{domain}-third.bank").read_bytes();require(sha(old)==pin)
            initial=migrate(g,old)
            states={"inherited":initial,"cold":[]};tried={a:set() for a in ARMS};rounds=[]
            for j in (1,2,3):
                cal,learn=data[f"{name}-{j-1}.bin"],data[f"{name}-{j}.bin"]
                pools={a:pool(root,g,states[a],cal,tried[a]) for a in ARMS}
                # Equal actual evaluation budget; report saturation explicitly.
                budget=min(4,*(len(pools[a][0]) for a in ARMS))
                r={"round":j,"budget":budget,"arms":{}}
                for a in ARMS:
                    levels=states[a];b=bank(g,levels)
                    before,bh=measure(root,b,learn);exact+=1
                    candidates,h=pools[a];trials=[]
                    for pair,count in candidates[:budget]:
                        next_levels=levels+[[pair]]
                        cb=bank(g,next_levels);cost,ah=measure(root,cb,learn);exact+=1;total_trials+=1
                        trials.append({"pair":pair,"count":count,"cost":cost,"gain":before-cost,"archive_sha256":ah})
                        tried[a].add(pair)
                    winner=min((x for x in trials if x["gain"]>0),key=lambda x:(x["cost"],x["pair"]),default=None)
                    if winner:states[a]=levels+[[winner["pair"]]]
                    require(states[a][:len(levels)]==levels)
                    r["arms"][a]={"eligible":len(candidates),"trials":trials,"winner":winner,
                      "prior_cost":before,"prior_archive_sha256":bh,"discovery_sha256":h,
                      "levels":list(map(len,states[a])),"bank_sha256":sha(bank(g,states[a]))}
                rounds.append(r)
            hold=data[f"{name}-4.bin"];final={}
            for a,levels in {**states,"frozen_inherited":initial,"frozen_cold":[]}.items():
                b=bank(g,levels);cost,h=measure(root,b,hold);exact+=1
                (out/f"{name}-{a}.bank").write_bytes(b)
                final[a]={"cost":cost,"archive_sha256":h,"bank_sha256":sha(b),"bank_bytes":len(b),"levels":list(map(len,levels))}
            require(states["inherited"][:len(initial)]==initial)
            cb,cr=compact_evaluate(root,g,states["inherited"],initial,data[f"{name}-3.bin"],hold)
            compaction_exact+=cr["exact_codec_replays"]
            cr["holdout_gain"]=final["inherited"]["cost"]-cr["holdout_cost"]
            (out/f"{name}-compact.bank").write_bytes(cb)
            result[name]={"compaction":cr,"initial_bank_sha256":pin,"initial_levels":list(map(len,initial)),
                 "rounds":rounds,"final":final,"holdout_sha256":sha(hold),
                 "inheritance_gain":final["cold"]["cost"]-final["inherited"]["cost"],
                 "continued_learning_gain":final["frozen_inherited"]["cost"]-final["inherited"]["cost"]}
    require(exact==17+3*(6+4)+total_trials and len(negative)==7)
    require(total_trials>0)
    require(all(any(r["budget"]>0 for r in v["rounds"]) for v in result.values()))
    report={"scope":"ALL_LEVEL_EXTERNAL_RENEWAL_MATCHED_PR75_INPUTS","domains":result,
      "exact_codec_replays":exact+compaction_exact,"learning_exact_codec_replays":exact,"compaction_exact_codec_replays":compaction_exact,"candidate_trials":total_trials,"depth_selftests":tests,
      "negative_controls":negative,"runtime_bytes":(W/"ix-variable").stat().st_size,
      "max_levels":16,"max_ids":2048,"max_expansion_bytes":160,
      "prior_silesia_test_overlap":False,"holdout_selection":False,"equal_actual_budget":True,
      "input_sha256":q["sha256"],"previously_measured_holdout":True,"eligibility":"ALL_EXISTING_LEVELS","prior_pr75_candidate_trials":0,"promotion":"NONE_AUTOMATIC"}
    dump(out/"RENEWAL.json",report)
    print("RENEWAL_LEARNING|"+json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":
    {"build":build,"prepare":prepare,"run":run}[sys.argv[1]]()
