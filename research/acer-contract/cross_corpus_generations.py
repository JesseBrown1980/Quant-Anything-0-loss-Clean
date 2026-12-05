#!/usr/bin/env python3
"""Cross-file generational learning: three isolated receivers, one new real
information source per receiver, same native codec and equal proposal budgets.
Canonical learning catalogs survive compaction. Never use holdout for selection.
"""
import hashlib,json,pathlib,struct,sys,tempfile,zipfile
from transfer_learning import N,sha,digest,require,measure,read_tar,tarwrite
from variable_external_learning import expand,bank
from third_level_composition import discover
from dependency_compaction import evaluate as compact_evaluate
from silesia_frozen_transfer import CORPUS
HERE=pathlib.Path(__file__).resolve().parent
FILES=("webster","mozilla","osdb")
ARMS=("ancestral","cumulative_cold","fresh")
SCRIPTS=("cross_corpus_generations.py","transfer_learning.py",
 "variable_external_learning.py","third_level_composition.py",
 "dependency_compaction.py","silesia_frozen_transfer.py","generational_learning.py")
PIN="0611921df4b2bdea68f33cb836fc5eacef8be50c51a2e4da877cfabbd4896ee7"
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def parse(g,b):
    require(len(b)>=42 and b[:8]==b"ACERIX16" and b[8:40]==digest(g))
    n=struct.unpack_from("<H",b,40)[0]
    require(n<=16 and len(b)>=42+2*n)
    counts=struct.unpack_from("<"+"H"*n,b,42)
    require(len(b)==42+2*n+4*sum(counts))
    pairs=list(struct.iter_unpack("<HH",b[42+2*n:]))
    pos=0;levels=[]
    for c in counts:levels.append(pairs[pos:pos+c]);pos+=c
    require(bank(g,levels)==b)
    return levels
def capsule(dest,items,gen,parent):
    dest.mkdir(parents=True,exist_ok=False)
    path=dest/"CAPSULE.tar";tarwrite(path,items)
    h=sha(path.read_bytes())
    dump(dest/"CAPSULE.json",{"generation":gen,"parent_sha256":parent,
      "sha256":h,"members":{k:sha(v) for k,v in items.items()},
      "capsule_bytes":path.stat().st_size})
    return h
def freeze():
    p=pathlib.Path("accepted")
    c=json.loads((p/"BANKS.json").read_text())
    old=read_tar(p/"BANKS.tar",c["sha256"],c["members"])
    g=old["glyph.bin"];b=old["bank-01.bin"]
    require(sha(b)==PIN and len(old["ix"])==461288)
    parse(g,b)
    items={"glyph.bin":g,"ix":old["ix"],"ancestral.bank":b,
           "cumulative_cold.bank":bank(g,[])}
    items.update({f"src-{s}":(HERE/s).read_bytes() for s in SCRIPTS})
    capsule(pathlib.Path("gen0"),items,0,None)
def prepare():
    hashes=set()
    for gen,name in enumerate(FILES,1):
        size,md5=CORPUS[name]
        with zipfile.ZipFile(pathlib.Path("corpus")/(name+".zip")) as z:
            ms=[m for m in z.infolist() if not m.is_dir() and pathlib.PurePosixPath(m.filename).name==name]
            require(len(ms)==1 and ms[0].file_size==size);raw=z.read(ms[0])
        require(len(raw)==size and hashlib.md5(raw).hexdigest()==md5)
        # PR73 evaluated prefix and midpoint only on these three files.
        offsets=[N,2*N,3*N,4*N]
        intervals=sorted((x,x+N) for x in [0,size//2]+offsets)
        require(all(a[1]<=b[0] for a,b in zip(intervals,intervals[1:])))
        data={};rows=[]
        for k,off in zip(("cal","learn1","learn2","hold"),offsets):
            b=raw[off:off+N];require(len(b)==N and sha(b) not in hashes)
            hashes.add(sha(b));data[k+".bin"]=b
            rows.append({"name":k+".bin","offset":off,"sha256":sha(b)})
        dest=pathlib.Path(f"input{gen}");dest.mkdir()
        tarwrite(dest/"INPUT.tar",data)
        dump(dest/"INPUT.json",{"generation":gen,"file":name,"source_bytes":size,"source_md5":md5,
           "source_sha256":sha(raw),"sha256":sha((dest/"INPUT.tar").read_bytes()),
           "members":{k:sha(v) for k,v in data.items()},"rows":rows})
    require(len(hashes)==12)
def pool(root,g,levels,cal,tried):
    exp=expand(g,levels);seen=set(exp)
    rows,h=discover(root,g,bank(g,levels),cal)
    eligible=[]
    for a,b,n in rows:
        require(0<=a<len(exp) and 0<=b<len(exp) and n>0)
        if n>=8 and (a,b) not in tried and exp[a]+exp[b] not in seen and len(exp[a])+len(exp[b])<=160:
            eligible.append(((a,b),n))
    if len(levels)>=16 or len(exp)>=2048:eligible=[]
    return eligible,h
def run(gen,source,inputs,dest):
    c=json.loads((source/"CAPSULE.json").read_text())
    q=json.loads((inputs/"INPUT.json").read_text())
    require(1<=gen<=3 and c["generation"]==gen-1 and q["generation"]==gen and q["file"]==FILES[gen-1])
    items=read_tar(source/"CAPSULE.tar",c["sha256"],c["members"])
    data=read_tar(inputs/"INPUT.tar",q["sha256"],q["members"])
    require(set(items)=={"glyph.bin","ix","ancestral.bank","cumulative_cold.bank",*(f"src-{s}" for s in SCRIPTS)})
    require(set(data)=={"cal.bin","learn1.bin","learn2.bin","hold.bin"} and all(len(b)==N for b in data.values()))
    for s in SCRIPTS:require(items[f"src-{s}"]==(HERE/s).read_bytes())
    g=items["glyph.bin"]
    initial={"ancestral":parse(g,items["ancestral.bank"]),"cumulative_cold":parse(g,items["cumulative_cold.bank"]),"fresh":[]}
    states=dict(initial);tried={a:set() for a in ARMS}
    exact=0;trials=0;rounds=[];final={}
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);(root/"glyph.bin").write_bytes(g)
        exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
        for j,(cal_key,learn_key) in enumerate((("cal.bin","learn1.bin"),("learn1.bin","learn2.bin")),1):
            cal,learn=data[cal_key],data[learn_key]
            pools={a:pool(root,g,states[a],cal,tried[a]) for a in ARMS}
            budget=min(4,*(len(pools[a][0]) for a in ARMS))
            row={"round":j,"budget":budget,"arms":{}}
            for a in ARMS:
                levels=states[a];old=bank(g,levels)
                before,bh=measure(root,old,learn);exact+=1
                candidates,h=pools[a];tested=[]
                for pair,n in candidates[:budget]:
                    b=bank(g,levels+[[pair]])
                    cost,ah=measure(root,b,learn);exact+=1;trials+=1
                    tried[a].add(pair)
                    tested.append({"pair":pair,"count":n,"cost":cost,"gain":before-cost,"archive_sha256":ah})
                win=min((v for v in tested if v["gain"]>0),key=lambda v:(v["cost"],v["pair"]),default=None)
                if win:states[a]=levels+[[win["pair"]]]
                require(states[a][:len(levels)]==levels)
                # Canonical serialization is checked after each independent round.
                b=bank(g,states[a]);require(parse(g,b)==states[a])
                row["arms"][a]={"eligible":len(candidates),"trials":tested,"winner":win,"prior_cost":before,
                  "prior_archive_sha256":bh,"discovery_sha256":h,"bank_sha256":sha(b)}
            rounds.append(row)
        # Holdout data is accessed only after all learning choices are fixed.
        hold=data["hold.bin"];learn=data["learn2.bin"]
        for a in ARMS:
            levels=states[a];b=bank(g,levels);start=bank(g,initial[a])
            require(levels[:len(initial[a])]==initial[a])
            baseline,basehash=measure(root,start,hold);exact+=1
            cost,h=measure(root,b,hold);exact+=1
            cb,cr=compact_evaluate(root,g,levels,initial[a],learn,hold);exact+=cr["exact_codec_replays"]
            final[a]={"initial_sha256":sha(start),"final_sha256":sha(b),"levels":list(map(len,levels)),
                "new_definitions":sum(map(len,levels))-sum(map(len,initial[a])),
                "bank_bytes":len(b),"frozen_holdout_cost":baseline,"frozen_holdout_sha256":basehash,
                "holdout_cost":cost,"holdout_archive_sha256":h,"continued_gain":baseline-cost,
                "compact":cr,"compact_gain":cost-cr["holdout_cost"]}
            if a!="fresh":items[a+".bank"]=b
            # Retain compact output in separate audit artifact, never replace canonical state.
            final[a]["compact_bank_hex"]=cb.hex()
    require(trials==3*sum(x["budget"] for x in rounds))
    require(trials>0)
    if gen==1:
        require(final["cumulative_cold"]==final["fresh"])
    h=capsule(dest,items,gen,c["sha256"])
    r={"generation":gen,"file":q["file"],"input_sha256":q["sha256"],"holdout_sha256":sha(data["hold.bin"]),
       "parent_capsule_sha256":c["sha256"],"output_capsule_sha256":h,
       "capsule_bytes":(dest/"CAPSULE.tar").stat().st_size,"runtime_bytes":len(items["ix"]),
       "canonical_state_bytes":sum(len(items[a+".bank"]) for a in ("ancestral","cumulative_cold")),
       "rounds":rounds,"final":final,"exact_codec_replays":exact,"candidate_trials":trials,
       "cumulative_vs_fresh_gain":final["fresh"]["holdout_cost"]-final["cumulative_cold"]["holdout_cost"],
       "ancestral_vs_fresh_gain":final["fresh"]["holdout_cost"]-final["ancestral"]["holdout_cost"],
       "compact_cumulative_vs_fresh_gain":final["fresh"]["compact"]["holdout_cost"]-final["cumulative_cold"]["compact"]["holdout_cost"],
       "old_training_bytes":0,"old_trial_ledger_bytes":0,"trial_history_reset_per_source":True}
    dump(dest/"RESULT.json",r)
    print("CROSS_GENERATION|"+json.dumps(r,sort_keys=True),flush=True)
def verify():
    root=pathlib.Path("reference");root.mkdir()
    source=pathlib.Path("gen0");results=[]
    for gen in (1,2,3):
        dest=root/f"gen{gen}"
        run(gen,source,pathlib.Path(f"input{gen}"),dest)
        source=dest
    for gen in (1,2,3):
        ref=root/f"gen{gen}";staged=pathlib.Path(f"staged{gen}")
        for f in ("CAPSULE.tar","CAPSULE.json","RESULT.json"):
            require((ref/f).read_bytes()==(staged/f).read_bytes())
        results.append(json.loads((ref/"RESULT.json").read_text()))
    for a,b in zip(results,results[1:]):
        require(a["output_capsule_sha256"]==b["parent_capsule_sha256"])
        for arm in ("ancestral","cumulative_cold"):
            require(a["final"][arm]["final_sha256"]==b["final"][arm]["initial_sha256"])
    out={"status":"PASS","scope":"THREE_CROSS_FILE_GENERATIONS_SILESIA_NEW_SLICES",
      "generations":results,"exact_capsule_matches":3,"exact_receipt_matches":3,
      "exact_transferred_bank_matches":6,"exact_codec_replays_total":2*sum(r["exact_codec_replays"] for r in results),
      "candidate_trials_total":2*sum(r["candidate_trials"] for r in results),
      "old_training_bytes":0,"old_trial_ledger_bytes":0,"holdout_selection":False,
      "previous_silesia_intervals_overlap":False,"same_algorithm_independent_runners":True,
      "cross_corpus_scope":"DISTINCT_FILES_WITHIN_SILESIA_NOT_THREE_SEPARATE_BENCHMARKS",
      "promotion":"NONE_AUTOMATIC"}
    dump(pathlib.Path("CROSS-GENERATION-ACCEPT.json"),out)
    print("CROSS_GENERATION_ACCEPT|"+json.dumps(out,sort_keys=True),flush=True)
if __name__=="__main__":
    mode=sys.argv[1]
    if mode=="freeze":freeze()
    elif mode=="prepare":prepare()
    elif mode=="run":run(int(sys.argv[2]),*(pathlib.Path(x) for x in sys.argv[3:6]))
    elif mode=="verify":verify()
    else:raise SystemExit("unknown operation")
