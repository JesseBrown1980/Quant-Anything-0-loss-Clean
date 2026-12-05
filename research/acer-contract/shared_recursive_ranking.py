#!/usr/bin/env python3
"""Shared exact ranking and learning-trial reuse on variable-level catalogs.
Direct and shared replicas must agree on all pool-relative ranks, decisions,
canonical banks, held-out costs and dependency compaction. Frozen weights only.
"""
import hashlib,json,pathlib,subprocess,sys,tempfile,zipfile
import quant_composition_anchor as qa
from cross_corpus_generations import parse,pool
from dependency_compaction import evaluate
from transfer_learning import N,sha,require,read_tar,tarwrite,measure
from variable_external_learning import expand,bank
from silesia_frozen_transfer import CORPUS
FILES={"mr":(1,2,6,7),"sao":(1,2,5,6),"x-ray":(1,2,6,7)}
ARMS=("frequency","neural_anchor","quant_anchor","hybrid_anchor")
CAP="ec6ce65857c881262b57fe931a08c4df8d8b66f5d08d8ff224a0dd5d792c8f1f"
PIN="532a03c1205038d709c4e8eb5caa7feb48112fb2f7aff851394ede3f01cdcc59"
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True)+"\n")
def prepare():
    out=pathlib.Path("new-input");out.mkdir();data={};rows=[]
    for name,offsets in FILES.items():
        size,md5=CORPUS[name]
        with zipfile.ZipFile(pathlib.Path("corpus")/(name+".zip")) as z:
            ms=[v for v in z.infolist() if not v.is_dir() and pathlib.PurePosixPath(v.filename).name==name]
            require(len(ms)==1 and ms[0].file_size==size);raw=z.read(ms[0])
        require(len(raw)==size and hashlib.md5(raw).hexdigest()==md5)
        offs=[x*N for x in offsets];intervals=sorted((v,v+N) for v in [0,size//2,*offs])
        require(all(a[1]<=b[0] for a,b in zip(intervals,intervals[1:])))
        for j,off in enumerate(offs):
            v=raw[off:off+N];require(len(v)==N);k=f"{name}-{j}.bin";data[k]=v
            rows.append({"name":k,"offset":off,"sha256":sha(v),"source_sha256":sha(raw),"source_md5":md5})
    require(len(data)==12 and len({sha(v) for v in data.values()})==12)
    tarwrite(out/"INPUT.tar",data)
    dump(out/"INPUT.json",{"sha256":sha((out/"INPUT.tar").read_bytes()),"members":{k:sha(v) for k,v in data.items()},"rows":rows})
def exec_twice(cmd,req):
    a=subprocess.run(cmd,input=req,text=True,capture_output=True,check=True,timeout=180).stdout
    require(a==subprocess.run(cmd,input=req,text=True,capture_output=True,check=True,timeout=180).stdout)
    return a.splitlines()
class Ranker:
    def __init__(self,shared):
        self.shared=shared;self.neural={};self.quant={}
        self.stats={"neural_requested":0,"neural_computed":0,"quant_requested":0,"quant_computed":0,"codec_requested":0,"codec_computed":0}
        self.files=sorted(p for p in pathlib.Path("models/weights").glob("*.q16") if not p.name.startswith("gslgnn"))
        self.l4=sorted(pathlib.Path("models/weights").glob("gslgnn*.q16"))
        require(len(self.files)==7 and len(self.l4)==2)
    def get(self,kind,keys,compute):
        require(len(set(keys))==len(keys))
        cache=getattr(self,kind)
        missing=[k for k in keys if not self.shared or k not in cache]
        self.stats[kind+"_requested"]+=len(keys);self.stats[kind+"_computed"]+=len(missing)
        if missing:
            rows=compute(missing);require(len(rows)==len(missing))
            cache.update(zip(missing,rows))
        return [cache[k] for k in keys]
    def neural_compute(self,keys):
        hashes=[(hashlib.sha256(a).digest(),hashlib.sha256(b).digest()) for a,b in keys]
        features=[[x*65536//255 for h in pair for x in h[:6]] for pair in hashes]
        a=[list(map(int,v.split())) for v in exec_twice(["./l012-rank",*map(str,self.files)],"".join(" ".join(map(str,x))+"\n" for x in features))]
        b=[list(map(int,v.split())) for v in exec_twice(["./l4-ix-rank",*map(str,self.l4)],"".join(x.hex()+" "+y.hex()+"\n" for x,y in hashes))]
        require(len(a)==len(b)==len(keys) and all(len(x)==7 for x in a) and all(len(x)==2 for x in b))
        for j in sorted({0,len(keys)-1}):require(a[j]==[qa.reference(p,features[j]) for p in self.files])
        return [x+y for x,y in zip(a,b)]
    def neural_rank(self,eligible,exp):
        keys=[(exp[a],exp[b]) for (a,b),_ in eligible]
        values=self.get("neural",keys,self.neural_compute)
        groups={};seen=set();excluded={}
        for name,v in zip([p.name for p in self.files+self.l4],zip(*values)):
            if len(set(v))==1:excluded[name]="CONSTANT";continue
            if v in seen:excluded[name]="DUPLICATE";continue
            seen.add(v);family="l4" if name.startswith("gslgnn") else name.split("_")[0]
            lookup={}
            for j,x in enumerate(sorted(v,reverse=True)):lookup.setdefault(x,j)
            groups.setdefault(family,[]).append([lookup[x] for x in v])
        score=[sum(1024*sum(v[j] for v in group)//len(group) for group in groups.values()) for j in range(len(keys))]
        order=sorted(range(len(keys)),key=lambda j:(score[j],-eligible[j][1],eligible[j][0]))
        return {eligible[j][0]:rank for rank,j in enumerate(order)},{"pairs":len(keys),"families":{k:len(v) for k,v in groups.items()},"excluded":excluded,"raw_score_sha256":sha(json.dumps(values,separators=(",",":")).encode()),"rank_sha256":sha(json.dumps(order).encode())}
    def quant_compute(self,keys):
        rows=exec_twice(["./quant8-ix-rank"],"".join(a.hex()+" "+b.hex()+"\n" for a,b in keys))
        require(len(rows)==len(keys));out=[]
        for (a,b),line in zip(keys,rows):
            d,t,h,n=line.split();x,y,z=qa.q8(a),qa.q8(b),qa.q8(a+b)
            require(int(d)==qa.distance(x,y) and int(n)==len(qa.pack(z,False))==3200)
            require(t==sha(qa.pack(z,False)) and h==sha(qa.pack(z,True)))
            out.append((int(d),t,h,int(n)))
        return out
    def quant_rank(self,eligible,exp):
        keys=[(exp[a],exp[b]) for (a,b),_ in eligible]
        rows=self.get("quant",keys,self.quant_compute)
        distances=[v[0] for v in rows];lookup={}
        for j,d in enumerate(sorted(distances)):lookup.setdefault(d,j)
        ranks={v[0]:lookup[d] for v,d in zip(eligible,distances)}
        return ranks,{"pairs":len(keys),"raw_score_sha256":sha(json.dumps(rows,separators=(",",":")).encode()),"distinct_distances":len(set(distances))}
    def select(self,arm,eligible,exp,budget):
        if arm=="frequency" or budget<4:return eligible[:budget],{}
        tail=eligible[3:];receipt={};nr={};qr={}
        if arm in ("neural_anchor","hybrid_anchor"):nr,receipt["neural"]=self.neural_rank(tail,exp)
        if arm in ("quant_anchor","hybrid_anchor"):qr,receipt["quant"]=self.quant_rank(tail,exp)
        choice=min(tail,key=lambda v:(nr.get(v[0],0)+qr.get(v[0],0),-v[1],v[0]))
        return eligible[:3]+[choice],receipt
    def cost(self,root,b,raw,cache):
        self.stats["codec_requested"]+=1
        if self.shared and b in cache:return cache[b]
        self.stats["codec_computed"]+=1
        ans=measure(root,b,raw);cache[b]=ans;return ans
def run(mode):
    require(mode in ("direct","shared"))
    source=pathlib.Path("previous");c=json.loads((source/"CAPSULE.json").read_text());require(c["sha256"]==CAP and c["generation"]==3)
    items=read_tar(source/"CAPSULE.tar",c["sha256"],c["members"])
    g=items["glyph.bin"];initial=items["cumulative_cold.bank"];require(sha(initial)==PIN and len(items["ix"])==461288)
    levels0=parse(g,initial)
    ip=pathlib.Path("new-input");q=json.loads((ip/"INPUT.json").read_text());data=read_tar(ip/"INPUT.tar",q["sha256"],q["members"])
    require(set(data)=={f"{d}-{j}.bin" for d in FILES for j in range(4)})
    out=pathlib.Path("result");out.mkdir();ranker=Ranker(mode=="shared");domains={};trials=0;logical=0;compaction_replays=0
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);(root/"glyph.bin").write_bytes(g);exe=root/"ix";exe.write_bytes(items["ix"]);exe.chmod(0o700)
        for d in FILES:
            states={a:list(levels0) for a in ARMS};tried={a:set() for a in ARMS};rounds=[]
            for j in (1,2):
                cal,learn=data[f"{d}-{j-1}.bin"],data[f"{d}-{j}.bin"]
                pools={a:pool(root,g,states[a],cal,tried[a]) for a in ARMS}
                budget=min(4,*(len(v[0]) for v in pools.values()));require(budget>0)
                row={"round":j,"budget":budget,"arms":{}};cache={}
                for a in ARMS:
                    levels=states[a];old=bank(g,levels);eligible,h=pools[a];exp=expand(g,levels)
                    chosen,rr=ranker.select(a,eligible,exp,budget)
                    require(len(chosen)==budget and len({p for p,n in chosen})==budget)
                    before,bh=ranker.cost(root,old,learn,cache);logical+=1;tested=[]
                    for pair,n in chosen:
                        b=bank(g,levels+[[pair]]);cost,ah=ranker.cost(root,b,learn,cache);logical+=1;trials+=1
                        tried[a].add(pair);tested.append({"pair":pair,"count":n,"cost":cost,"gain":before-cost,"archive_sha256":ah})
                    win=min((v for v in tested if v["gain"]>0),key=lambda v:(v["cost"],v["pair"]),default=None)
                    if win:states[a]=levels+[[win["pair"]]]
                    require(states[a][:len(levels)]==levels and parse(g,bank(g,states[a]))==states[a])
                    row["arms"][a]={"eligible":len(eligible),"discovery_sha256":h,"ranking":rr,"trials":tested,"winner":win,"prior_cost":before,"prior_archive_sha256":bh,"bank_sha256":sha(bank(g,states[a]))}
                rounds.append(row)
            # No holdout data used in selection.
            hold=data[f"{d}-3.bin"];learn=data[f"{d}-2.bin"];cache={}
            baseline,bh=ranker.cost(root,initial,hold,cache);logical+=1;final={}
            for a in ARMS:
                levels=states[a];b=bank(g,levels);require(levels[:len(levels0)]==levels0)
                cost,h=ranker.cost(root,b,hold,cache);logical+=1
                cb,cr=evaluate(root,g,levels,levels0,learn,hold);compaction_replays+=cr["exact_codec_replays"]
                (out/f"{d}-{a}.bank").write_bytes(b);(out/f"{d}-{a}-compact.bank").write_bytes(cb)
                final[a]={"bank_sha256":sha(b),"levels":list(map(len,levels)),"new_definitions":len(levels)-len(levels0),"holdout_cost":cost,"holdout_gain":baseline-cost,"holdout_archive_sha256":h,"compact":cr}
            domains[d]={"rounds":rounds,"final":final,"frozen_holdout_cost":baseline,"frozen_holdout_sha256":bh,"holdout_sha256":sha(hold)}
    require(trials==sum(4*r["budget"] for v in domains.values() for r in v["rounds"]) and logical==ranker.stats["codec_requested"])
    require(ranker.stats["neural_requested"]>0 and ranker.stats["quant_requested"]>0)
    if mode=="direct":require(all(ranker.stats[k+"_requested"]==ranker.stats[k+"_computed"] for k in ("neural","quant","codec")))
    else:require(all(ranker.stats[k+"_requested"]>ranker.stats[k+"_computed"] for k in ("neural","quant","codec")))
    receipt={"scope":"VARIABLE_LEVEL_FROZEN_NEURAL_QUANT_RECURSIVE_LEARNING","domains":domains,"input_sha256":q["sha256"],"parent_capsule_sha256":CAP,
      "initial_bank_sha256":PIN,"candidate_trials_logical":trials,"codec_requested":logical,"compaction_replays_per_replica":compaction_replays,
      "total_holdout_gains":{a:sum(v["final"][a]["holdout_gain"] for v in domains.values()) for a in ARMS},
      "total_compact_holdout_gains":{a:sum(v["frozen_holdout_cost"]-v["final"][a]["compact"]["holdout_cost"] for v in domains.values()) for a in ARMS},
      "decoder_model_bytes":0,"original_neural_weights_updated":False,"shared_cache_key":"EXACT_ORDERED_CHILD_BYTES_AND_PER_SLICE_BANK_BYTES","promotion":"NONE_AUTOMATIC"}
    dump(out/"RANKING.json",receipt);dump(pathlib.Path("COUNTS.json"),{"mode":mode,**ranker.stats})
    print("RECURSIVE_RANK|"+json.dumps(receipt,sort_keys=True),flush=True)
    print("RECURSIVE_COUNTS|"+json.dumps(ranker.stats,sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare()
    elif sys.argv[1]=="run":run(sys.argv[2])
    else:raise SystemExit("unknown operation")
