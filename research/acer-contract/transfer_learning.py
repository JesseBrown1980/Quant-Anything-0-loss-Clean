#!/usr/bin/env python3
"""Transfer composed specialist banks and sufficient ranking state.
No original training samples or trial ledger are used by the receiver.
State preserves first-level IDs, second-level definitions, tried pairs and
signed endpoint credits. This is bounded glyph learning, not arbitrary synthesis.
"""
import hashlib,json,pathlib,struct,subprocess,sys,tarfile,io,tempfile
W=pathlib.Path("work")
N=1000000
DOMAINS=("wiki","code","table")
PINS={"wiki":"1804a52f3343b8c1b4b65be2fc3f4b1bf17c0807d1fb5c2a22f94fa0db145d9f",
      "code":"2243569a3abdaf490c79bddeeeb2ee978b785f0604085f3d3530f89ec88d8346",
      "table":"afbce77c763a3fbd4940ebb65525e4307f246d0e7cd26660686529cb4ebc6c28"}
MAGIC=b"WRXFER01"
HEAD=struct.Struct("<8sHHHH32s")
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(b):return hashlib.sha256(b).digest()
def require(ok):
    if not ok:raise ValueError("invalid transfer state")
def glyphs(g):
    require(len(g)==3080 and g[:8]==b"ACERGM01")
    exp=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",g[8:]):
        require(a<len(exp) and b<len(exp))
        exp.append(exp[a]+exp[b])
    return exp
def split_bank(bank,g):
    require(len(bank)>=44 and bank[:8]==b"ACERIX01" and bank[8:40]==digest(g))
    n1,n2=struct.unpack_from("<HH",bank,40)
    require(n1<=512 and n2<=512 and len(bank)==44+4*(n1+n2))
    pairs=list(struct.iter_unpack("<HH",bank[44:]))
    first,second=pairs[:n1],pairs[n1:]
    exp=glyphs(g)
    for level in (first,second):
        require(len(set(level))==len(level))
        bound=len(exp)
        for a,b in level:
            require(a<bound and b<bound and len(exp[a])+len(exp[b])<=160)
            exp.append(exp[a]+exp[b])
    require(len(set(exp))==len(exp))
    return first,second,exp
def make_bank(g,first,second):
    return b"ACERIX01"+digest(g)+struct.pack("<HH",len(first),len(second))+b"".join(struct.pack("<HH",*p) for p in first+second)
def add_credit(stats,pair,gain):
    for x in set(pair):
        t,c=stats.get(x,(0,0));stats[x]=(t+gain,c+1)
def seal(s,g):
    b=s["bank"];first,second,_=split_bank(b,g)
    tried=sorted(s["tried"]);stats=s["stats"]
    require(len(tried)<=512 and len(stats)<=1536 and 0<=s["round"]<=128)
    require(len(tried)<=4*s["round"] and all(max(p)<1024+len(first) and max(p)>=1024 for p in tried))
    counts={}
    for p in tried:
        for x in set(p):counts[x]=counts.get(x,0)+1
    require(counts=={x:c for x,(_,c) in stats.items()})
    out=bytearray(HEAD.pack(MAGIC,s["round"],len(b),len(tried),len(stats),digest(g)))
    out.extend(b)
    for p in tried:out.extend(struct.pack("<HH",*p))
    for x,(t,c) in sorted(stats.items()):out.extend(struct.pack("<HqH",x,t,c))
    return bytes(out)+digest(out)
def open_state(b,g):
    require(len(b)>=HEAD.size+32 and digest(b[:-32])==b[-32:])
    magic,r,nb,nt,ns,dh=HEAD.unpack_from(b)
    require(magic==MAGIC and dh==digest(g) and len(b)==HEAD.size+nb+4*nt+12*ns+32)
    pos=HEAD.size;bank=b[pos:pos+nb];pos+=nb
    tried=list(struct.iter_unpack("<HH",b[pos:pos+4*nt]));pos+=4*nt
    stats={x:(t,c) for x,t,c in struct.iter_unpack("<HqH",b[pos:-32])}
    s={"round":r,"bank":bank,"tried":set(tried),"stats":stats}
    require(len(s["tried"])==nt and len(stats)==ns and seal(s,g)==b)
    return s
def fields(line):return dict(x.split("=",1) for x in line.split("|")[1:])
def discovery(root,g,bank,raw):
    first,_,_=split_bank(bank,g)
    # Observe the first-level stream: new second-level definitions may only
    # refer to immutable base and first-level IDs, never mutable offsets.
    p=root/"discover-bank.bin";p.write_bytes(make_bank(g,first,[]))
    f=root/"discover-input.bin";f.write_bytes(raw)
    args=[str((root/"ix-compose").resolve()),"discover-level",str(root/"glyph.bin"),str(f),str(p)]
    a=subprocess.run(args,text=True,capture_output=True,check=True).stdout
    f.unlink();p.unlink()
    head,*lines=a.splitlines();h=fields(head)
    require(h["source_sha256"]==sha(raw) and h["dict_sha256"]==sha(g) and h["inverse"]=="EXACT")
    rows=[tuple(map(int,l.split())) for l in lines]
    require(len(rows)==int(h["pairs"]) and rows==sorted(rows,key=lambda x:(-x[2],x[:2])))
    require(len({(a,b) for a,b,n in rows})==len(rows))
    return rows,sha(a.encode())
def measure(root,bank,raw):
    p=root/"candidate.bin";p.write_bytes(bank)
    args=[str((root/"ix").resolve()),"encode",str(root/"glyph.bin"),str(p)]
    e=subprocess.run(args,input=raw,capture_output=True,check=True,timeout=60)
    d=subprocess.run([args[0],"decode",*args[2:]],input=e.stdout,capture_output=True,check=True,timeout=60)
    p.unlink()
    require(d.stdout==raw and e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr)
    return len(e.stdout)+len(bank),sha(e.stdout)
def advance(root,g,s,cal,raw):
    first,second,exp=split_bank(s["bank"],g);seen=set(exp)
    rows,receipt=discovery(root,g,s["bank"],cal)
    eligible=[]
    for a,b,n in rows:
        p=(a,b)
        require(0<=a<1024+len(first) and 0<=b<1024+len(first) and n>0)
        if n>=8 and max(p)>=1024 and p not in s["tried"] and p not in second and exp[a]+exp[b] not in seen and len(exp[a])+len(exp[b])<=160:
            eligible.append((p,n))
    def credit(p):
        return sum(1024*s["stats"].get(x,(0,0))[0]//(s["stats"].get(x,(0,0))[1]+2) for x in set(p))
    chosen=eligible[:1]
    if chosen:
        chosen+=sorted(eligible[1:],key=lambda x:(-credit(x[0]),-x[1],x[0]))[:3]
    before,before_sha=measure(root,s["bank"],raw)
    trials=[]
    for pair,count in chosen:
        b=make_bank(g,first,second+[pair])
        c,h=measure(root,b,raw);gain=before-c
        trials.append({"pair":list(pair),"count":count,"gain":gain,"cost":c,"archive_sha256":h})
        s["tried"].add(pair);add_credit(s["stats"],pair,gain)
    win=min((t for t in trials if t["gain"]>0),key=lambda t:(t["cost"],t["pair"]),default=None)
    if win:s["bank"]=make_bank(g,first,second+[tuple(win["pair"])])
    s["round"]+=1
    state=seal(s,g);require(open_state(state,g)==s)
    return {"calibration_sha256":sha(cal),"source_sha256":sha(raw),"discovery_sha256":receipt,
      "prior_cost":before,"prior_archive_sha256":before_sha,"trials":trials,"winner":win,
      "state_sha256":sha(state),"state_bytes":len(state),"bank_sha256":sha(s["bank"]),
      "exact_replays":1+len(trials)}
def generated(domain,b):
    out=bytearray();i=0
    while len(out)<N:
        if domain=="code":
            line=f"impl Socket{i%67} {{ pub fn send_{i}(&self, n: u32) -> u32 {{ (n ^ {i%137}) + {b+i%37} }} }}\n"
        else:
            line=f"zone={i%47};seq={i};phase={b};reading={(i*89+b*53)%100003};valid={(i+b)%2};channel={i%11}\n"
        out.extend(line.encode());i+=1
    return bytes(out[:N])
def tarwrite(path,items):
    with tarfile.open(path,"w",format=tarfile.USTAR_FORMAT) as t:
        for name,b in sorted(items.items()):
            h=tarfile.TarInfo(name);h.size=len(b);h.mtime=0;h.mode=0o755 if name in ("ix","ix-compose") else 0o644
            t.addfile(h,io.BytesIO(b))
def prepare():
    g=(W/"FROZEN-MERGES.bin").read_bytes();glyphs(g)
    report=json.loads((W/"HIERARCHICAL-COMPOSITION.json").read_text())
    require(report["exact_codec_replays"]==36 and report["matched_budget"])
    items={"glyph.bin":g,"ix":(W/"ix").read_bytes(),"ix-compose":(W/"ix-compose").read_bytes(),
      "learner.py":pathlib.Path(__file__).read_bytes()}
    state_bytes={}
    for domain in DOMAINS:
        bank=(W/f"COMPOSE-{domain}-composed.bin").read_bytes();require(sha(bank)==PINS[domain])
        arm=report["domains"][domain]["arms"]["composed"]
        require(arm["bank_sha256"]==PINS[domain] and len(arm["trials"])==4)
        s={"round":1,"bank":bank,"tried":set(),"stats":{}}
        for t in arm["trials"]:
            p=tuple(t["pair"]);s["tried"].add(p);add_credit(s["stats"],p,t["gain"])
        b=seal(s,g);require(open_state(b,g)==s)
        items[f"{domain}.state"]=b;state_bytes[domain]=len(b)
    tarwrite(W/"LEARNING-CAPSULE.tar",items)
    raw={}
    for i,p in enumerate((12,13,17,18)):
        a=(W/f"stream-{p:02}.bin").read_bytes();require(len(a)==9*N)
        raw[f"wiki-{i}.bin"]=a[8*N:]
        for d in ("code","table"):raw[f"{d}-{i}.bin"]=generated(d,41+i)
    require(len({sha(b) for b in raw.values()})==12)
    tarwrite(W/"NEW-BATCHES.tar",raw)
    r={"capsule_sha256":sha((W/"LEARNING-CAPSULE.tar").read_bytes()),
      "batches_sha256":sha((W/"NEW-BATCHES.tar").read_bytes()),
      "members":{k:sha(v) for k,v in items.items()},"batches":{k:sha(v) for k,v in raw.items()},
      "state_bytes":state_bytes,"capsule_bytes":(W/"LEARNING-CAPSULE.tar").stat().st_size,
      "dictionary_bytes":len(g),"runtime_bytes":len(items["ix"])+len(items["ix-compose"]),
      "learner_source_bytes":len(items["learner.py"]),"old_training_bytes":0,"old_ledger_bytes":0}
    (W/"TRANSFER-PINS.json").write_text(json.dumps(r,sort_keys=True)+"\n")
def read_tar(path,pin,names):
    require(path.stat().st_size<=64*1024*1024 and sha(path.read_bytes())==pin)
    with tarfile.open(path,"r:") as t:
        ms=t.getmembers();require(len(ms)==len(names) and {m.name for m in ms}==set(names))
        require(all(m.isfile() and 0<=m.size<=16*1024*1024 for m in ms))
        result={m.name:t.extractfile(m).read() for m in ms}
    require(all(sha(b)==names[n] for n,b in result.items()))
    return result
def replay(source,output):
    pins=json.loads((source/"TRANSFER-PINS.json").read_text())
    items=read_tar(source/"LEARNING-CAPSULE.tar",pins["capsule_sha256"],pins["members"])
    batches=read_tar(source/"NEW-BATCHES.tar",pins["batches_sha256"],pins["batches"])
    require(set(items)=={"glyph.bin","ix","ix-compose","learner.py",*(f"{d}.state" for d in DOMAINS)})
    require(items["learner.py"]==pathlib.Path(__file__).read_bytes())
    g=items["glyph.bin"];result={};exact=0;rejected=0;restarts=0
    with tempfile.TemporaryDirectory() as temp:
        root=pathlib.Path(temp)
        for n in ("glyph.bin","ix","ix-compose"):
            p=root/n;p.write_bytes(items[n])
            if n!="glyph.bin":p.chmod(0o700)
        for domain in DOMAINS:
            initial=items[f"{domain}.state"];seed=open_state(initial,g)
            require(sha(seed["bank"])==PINS[domain])
            for off in (0,HEAD.size,len(initial)-1):
                bad=bytearray(initial);bad[off]^=1
                try:open_state(bad,g)
                except ValueError:rejected+=1
                else:raise AssertionError("corrupt state accepted")
            full=open_state(initial,g);neutral=open_state(initial,g)
            neutral["stats"]={x:(0,c) for x,(_,c) in neutral["stats"].items()}
            states={"transferred":full,"neutral":neutral};rows=[]
            for j in (1,2):
                cal=batches[f"{domain}-{j-1}.bin"];raw=batches[f"{domain}-{j}.bin"]
                frozen_cost,h=measure(root,seed["bank"],raw);exact+=1
                row={"batch":j,"frozen_cost":frozen_cost,"frozen_archive_sha256":h}
                for name,s in states.items():
                    v=advance(root,g,s,cal,raw);exact+=v["exact_replays"]
                    states[name]=open_state(seal(s,g),g);restarts+=1
                    row[name]=v
                rows.append(row)
            hold=batches[f"{domain}-3.bin"];frozen_cost,h=measure(root,seed["bank"],hold);exact+=1
            final={}
            for name,s in states.items():
                b=seal(s,g);first,second,_=split_bank(s["bank"],g)
                oldfirst,oldsecond,_=split_bank(seed["bank"],g)
                require(first==oldfirst and second[:len(oldsecond)]==oldsecond)
                cost,d=measure(root,s["bank"],hold);exact+=1
                output.mkdir(parents=True,exist_ok=True)
                (output/f"{domain}-{name}.state").write_bytes(b)
                final[name]={"state_sha256":sha(b),"state_bytes":len(b),"bank_sha256":sha(s["bank"]),
                   "holdout_gain_vs_frozen":frozen_cost-cost,"archive_sha256":d,"new_definitions":len(second)-len(oldsecond)}
            result[domain]={"rounds":rows,"final":final,"holdout_sha256":sha(hold),
              "frozen_holdout_cost":frozen_cost,"frozen_holdout_archive_sha256":h}
    require(rejected==9 and restarts==12)
    report={"scope":"TRANSFERRED_SPECIALIST_BANK_AND_ENDPOINT_CREDITS_CONTINUED_LEARNING",
      "domains":result,"exact_codec_replays":exact,"restart_checks":restarts,"corruption_rejected":rejected,
      "initial_state_bytes":pins["state_bytes"],"capsule_bytes":pins["capsule_bytes"],
      "runtime_bytes":pins["runtime_bytes"],"old_training_bytes":0,"old_ledger_bytes":0,
      "original_neural_weights_updated":False,"synthetic_code_table":True,"wiki_not_independent_corpus":True}
    (output/"TRANSFER-RESULT.json").write_text(json.dumps(report,sort_keys=True)+"\n")
    print("TRANSFER_RESULT|"+json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare()
    elif sys.argv[1]=="replay":replay(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))
    else:raise SystemExit("unknown operation")
