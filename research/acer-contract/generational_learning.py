#!/usr/bin/env python3
"""Three-generation transfer: each receiver gets only predecessor capsule and
new inputs. Same learner code, independent processes/runners, deterministic
single-runner sequential reference. Historical credit benefit is measured, not assumed.
"""
import json,os,pathlib,sys,tempfile
from transfer_learning import (W,N,DOMAINS,sha,require,open_state,seal,split_bank,
    advance,measure,tarwrite,read_tar)
HERE=pathlib.Path(__file__).resolve().parent
ARMS=("persistent","neutral")
START={
 "wiki":"9ba2225438b44be20f5b1703dca7c071d8e9c6812c4061bafff7e9cdd112fa64",
 "code":"0e2b20d1e934d1ccb8b4d7838774dd21d8bb409e1db86a6e9b71fa2bac6154ad",
 "table":"05f0d9f66707068c1a3d7176ab82ac82796303dbfbf2de162582579780724369"}
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True)+"\n")
def capsule(dest,items,gen,parent):
    dest.mkdir(parents=True,exist_ok=True)
    tarwrite(dest/"CAPSULE.tar",items)
    h=sha((dest/"CAPSULE.tar").read_bytes())
    dump(dest/"CAPSULE.json",{"generation":gen,"parent_sha256":parent,"sha256":h,
      "members":{k:sha(v) for k,v in items.items()},
      "capsule_bytes":(dest/"CAPSULE.tar").stat().st_size})
    return h
def generated(domain,gen,j):
    b=bytearray();i=0
    while len(b)<N:
        if domain=="code":
            line=f"impl Channel{i%73} {{ pub fn recv_{i}(&self, v: u32) -> u32 {{ (v + {gen*11+j+i%149}) ^ {i%89} }} }}\n"
        else:
            line=f"region={i%43};seq={i};cycle={gen};phase={j};reading={(i*113+gen*47+j*31)%100003};valid={(i+j)%2};channel={i%19}\n"
        b.extend(line.encode());i+=1
    return bytes(b[:N])
def prepare():
    glyph=(W/"FROZEN-MERGES.bin").read_bytes()
    items={"glyph.bin":glyph,"ix-compose":(W/"ix-compose").read_bytes(),
           "transfer_learning.py":(HERE/"transfer_learning.py").read_bytes(),
           "generational_learning.py":pathlib.Path(__file__).read_bytes()}
    for d in DOMAINS:
        b=(pathlib.Path("previous")/f"{d}-transferred.state").read_bytes()
        require(sha(b)==START[d]);s=open_state(b,glyph)
        items[f"{d}.baseline"]=s["bank"]
        for a in ARMS:items[f"{d}-{a}.state"]=b
    capsule(pathlib.Path("gen0"),items,0,None)
    hashes=set()
    for gen,part in enumerate((12,13,17),1):
        raw=(W/f"stream-{part:02}.bin").read_bytes()
        require(len(raw)==12*N)
        samples={}
        for j,kind in enumerate(("cal","learn","hold")):
            samples[f"wiki-{kind}.bin"]=raw[(9+j)*N:(10+j)*N]
            for d in ("code","table"):samples[f"{d}-{kind}.bin"]=generated(d,gen,j)
        require(len(samples)==9 and all(len(b)==N for b in samples.values()))
        for b in samples.values():
            h=sha(b);require(h not in hashes);hashes.add(h)
        dest=pathlib.Path(f"input{gen}");dest.mkdir()
        tarwrite(dest/"INPUT.tar",samples)
        dump(dest/"INPUT.json",{"generation":gen,"sha256":sha((dest/"INPUT.tar").read_bytes()),
          "members":{k:sha(v) for k,v in samples.items()}})
    require(len(hashes)==27)
def run(gen,source,inputs,dest):
    c=json.loads((source/"CAPSULE.json").read_text());i=json.loads((inputs/"INPUT.json").read_text())
    require(c["generation"]==gen-1 and i["generation"]==gen)
    items=read_tar(source/"CAPSULE.tar",c["sha256"],c["members"])
    data=read_tar(inputs/"INPUT.tar",i["sha256"],i["members"])
    expected={"glyph.bin","ix-compose","transfer_learning.py","generational_learning.py"}
    expected|={f"{d}.baseline" for d in DOMAINS}|{f"{d}-{a}.state" for d in DOMAINS for a in ARMS}
    require(set(items)==expected and set(data)=={f"{d}-{k}.bin" for d in DOMAINS for k in ("cal","learn","hold")})
    require(items["generational_learning.py"]==pathlib.Path(__file__).read_bytes() and
            items["transfer_learning.py"]==(HERE/"transfer_learning.py").read_bytes())
    g=items["glyph.bin"];results={};exact=0;matched=True
    with tempfile.TemporaryDirectory() as temp:
        root=pathlib.Path(temp)
        (root/"glyph.bin").write_bytes(g)
        exe=root/"ix-compose";exe.write_bytes(items["ix-compose"]);exe.chmod(0o700)
        os.link(exe,root/"ix") # Same stripped native binary handles discovery and IX codec.
        for d in DOMAINS:
            cal,learn,hold=(data[f"{d}-{k}.bin"] for k in ("cal","learn","hold"))
            baseline=items[f"{d}.baseline"];bf,bs,_=split_bank(baseline,g)
            fixed,fh=measure(root,baseline,hold);exact+=1
            rows={}
            for arm in ARMS:
                key=f"{d}-{arm}.state";initial=items[key];s=open_state(initial,g)
                first,second,_=split_bank(s["bank"],g)
                require(first==bf and second[:len(bs)]==bs)
                oldtried=s["tried"].copy();oldround=s["round"]
                if arm=="neutral":
                    s["stats"]={x:(0,c) for x,(_,c) in s["stats"].items()}
                step=advance(root,g,s,cal,learn);exact+=step["exact_replays"]
                out=seal(s,g);restored=open_state(out,g)
                require(restored==s and s["round"]==oldround+1 and oldtried<=s["tried"])
                newfirst,newsecond,_=split_bank(s["bank"],g)
                require(newfirst==first and newsecond[:len(second)]==second)
                cost,h=measure(root,s["bank"],hold);exact+=1
                items[key]=out
                rows[arm]={"input_state_sha256":sha(initial),"output_state_sha256":sha(out),
                   "state_bytes":len(out),"new_definitions":len(newsecond)-len(second),
                   "cumulative_new_definitions":len(newsecond)-len(bs),
                   "holdout_cost":cost,"holdout_gain_vs_initial":fixed-cost,
                   "holdout_archive_sha256":h,"step":step}
            matched &= all(len(rows[a]["step"]["trials"])==4 for a in ARMS)
            results[d]={"arms":rows,"frozen_holdout_cost":fixed,"frozen_holdout_sha256":fh,
                "holdout_sha256":sha(hold)}
    next_sha=capsule(dest,items,gen,c["sha256"])
    r={"generation":gen,"parent_capsule_sha256":c["sha256"],"output_capsule_sha256":next_sha,
       "input_sha256":i["sha256"],"domains":results,"exact_codec_replays":exact,
       "full_trial_budget":matched,"state_roundtrip_checks":6,"old_training_data_transferred":0,
       "old_trial_ledgers_transferred":0,"native_runtime_bytes":len(items["ix-compose"]),
       "state_bytes_total":sum(len(items[f"{d}-{a}.state"]) for d in DOMAINS for a in ARMS),
       "capsule_bytes":(dest/"CAPSULE.tar").stat().st_size}
    dump(dest/"RESULT.json",r)
    print("GENERATION|"+json.dumps(r,sort_keys=True),flush=True)
def verify():
    # The reference path sees all inputs, but uses no staged outcomes.
    root=pathlib.Path("reference");root.mkdir(exist_ok=True)
    source=pathlib.Path("gen0")
    for gen in (1,2,3):
        dest=root/f"gen{gen}"
        run(gen,source,pathlib.Path(f"input{gen}"),dest)
        source=dest
    result=[]
    for gen in (1,2,3):
        staged=pathlib.Path(f"staged{gen}");ref=root/f"gen{gen}"
        for f in ("CAPSULE.tar","CAPSULE.json","RESULT.json"):
            require((staged/f).read_bytes()==(ref/f).read_bytes())
        result.append(json.loads((staged/"RESULT.json").read_text()))
    out={"status":"PASS","scope":"THREE_SUCCESSIVE_INDEPENDENT_RECEIVERS",
      "generations":result,"exact_receipt_matches":3,"exact_capsule_matches":3,
      "exact_generation_state_matches":18,"exact_codec_replays_total":2*sum(r["exact_codec_replays"] for r in result),
      "all_full_trial_budgets":all(r["full_trial_budget"] for r in result),
      "independent_algorithm":"NOT_CLAIMED","old_training_data_transferred":0,
      "historical_ledger_transferred":0,"synthetic_code_table":True,"wiki_not_independent_corpus":True}
    dump(pathlib.Path("GENERATION-ACCEPT.json"),out)
    print("GENERATION_ACCEPT|"+json.dumps(out,sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare()
    elif sys.argv[1]=="run":run(int(sys.argv[2]),*(pathlib.Path(x) for x in sys.argv[3:6]))
    elif sys.argv[1]=="verify":verify()
    else:raise SystemExit("unknown operation")
