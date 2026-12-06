#!/usr/bin/env python3
"""Independent exact playback of the native immutable registry snapshots."""
import collections,hashlib,json,pathlib,struct
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True,indent=2)+"\n")
out=P("native-union")
def prepare():
    p=P("accepted-population")
    r=json.loads((p/"RESULT.json").read_text())
    a=json.loads(P("accepted-play/PARTICIPANT-PLAY.json").read_text())
    assert r["status"]==a["status"]=="PASS" and a["exact"]==284
    g=(p/"glyph.bin").read_bytes()
    assert sha(g)==r["glyph_sha256"]
    banks={"g1":{x["id"]:x["bank_sha256"] for x in r["history"] if x["generation"]==1}}
    for arm in ("isolated","exchange"):banks[arm]={x["id"]:x["bank_sha256"] for x in r["rows"] if x["arm"]==arm}
    for arm,h in banks.items():
        assert set(h)==set(range(142))
        assert all(sha((p/f"{i:03}-{arm}.bank").read_bytes())==h[i] for i in h)
    (out/"glyph.bin").write_bytes(g)
    dump(out/"EXPECT.json",{"scope":"NATIVE_IMMUTABLE_UNION","banks":{a:[h[i] for i in range(142)] for a,h in banks.items()},"glyph_sha256":sha(g),"source_result_sha256":sha((p/"RESULT.json").read_bytes()),"source_acceptance_sha256":sha(P("accepted-play/PARTICIPANT-PLAY.json").read_bytes())})
def play():
    e=json.loads((out/"EXPECT.json").read_text())
    g=(out/"glyph.bin").read_bytes();assert sha(g)==e["glyph_sha256"]
    binding=hashlib.sha256(g).digest();base=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",g[8:]):
        assert a<len(base) and b<len(base);base.append(base[a]+base[b])
    assert len(base)==len(set(base))==1024
    def reader(b,magic):
        assert b[:8]==magic and b[8:40]==binding
        pos=40
        def take(n):
            nonlocal pos
            assert 0<=n<=len(b)-pos
            x=b[pos:pos+n];pos+=n;return x
        def u():return int.from_bytes(take(2),"little")
        def done():assert pos==len(b)
        return take,u,done
    def registry(blob):
        take,u,done=reader(blob,b"COLREG01")
        pool=[]
        for _ in range(u()):
            n,m=u(),u();assert 0<n and 0<m and n+m<=160
            pool.append((take(n),take(m)))
        done();assert len(set(pool))==len(pool)
        return pool
    def maps(blob,pool,expected,previous):
        take,u,done=reader(blob,b"COLMAP01")
        assert u()==142
        known=list(previous);counts=collections.Counter();calls=0;copied=0
        for h in expected:
            exp=base.copy();ids={v:i for i,v in enumerate(exp)}
            depth=u();assert depth<=16
            sizes=[];pairs=[]
            for _ in range(depth):
                n=u();assert 0<n<=512;sizes.append(n);bound=len(exp)
                for _ in range(n):
                    j=u();assert j<len(pool)
                    a,b=pool[j];assert a in ids and b in ids
                    ia,ib=ids[a],ids[b];assert ia<bound and ib<bound
                    v=a+b;assert v not in ids and len(v)<=160
                    if j>=len(known):
                        assert j==len(known);known.append(pool[j])
                    assert known[j]==pool[j]
                    counts[j]+=1;calls+=1;copied+=len(v)
                    pairs.append((ia,ib));ids[v]=len(exp);exp.append(v)
            assert len(exp)<=2048
            bank=b"ACERIX16"+binding+struct.pack("<H",depth)
            bank+=b"".join(struct.pack("<H",n) for n in sizes)
            bank+=b"".join(struct.pack("<HH",a,b) for a,b in pairs)
            assert sha(bank)==h
        done();assert known==pool
        return {"exact_banks":142,"baseline_concat":calls,"registry_new":len(pool)-len(previous),"registry_hits":calls-len(pool)+len(previous),"baseline_concat_bytes":copied,"registry_concat_bytes":sum(len(a)+len(b) for a,b in pool[len(previous):]),"stable_ids":len(pool)}
    previous=[];results={};negative=0
    for arm in ("g1","isolated","exchange"):
        b=(out/(arm+".registry")).read_bytes();m=(out/(arm+".maps")).read_bytes()
        pool=registry(b);assert pool[:len(previous)]==previous
        result=maps(m,pool,e["banks"][arm],previous);results[arm]=result
        for bad in (m[:-1],m+b"x",m[:8]+bytes(32)+m[40:]):
            try:maps(bad,pool,e["banks"][arm],previous)
            except AssertionError:negative+=1
            else:raise AssertionError("invalid map accepted")
        previous=pool
    assert sum(x["baseline_concat"] for x in results.values())==3209 and len(previous)==27
    r={"status":"PASS","exact_banks":426,"negative_rejections":negative,"results":results,"total_concat":sum(x["baseline_concat"] for x in results.values()),"total_unique":len(previous),"total_hits":sum(x["registry_hits"] for x in results.values()),"scope":"IMMUTABLE_CATALOG_EXPANSION_ONLY","runtime_speedup_measured":False}
    dump(P("NATIVE-UNION-PLAY.json"),r);print("NATIVE_UNION_PLAY|"+json.dumps(r,sort_keys=True),flush=True)
if __name__=="__main__":
    import sys
    assert sys.argv[1] in ("prepare","play")
    (prepare if sys.argv[1]=="prepare" else play)()
