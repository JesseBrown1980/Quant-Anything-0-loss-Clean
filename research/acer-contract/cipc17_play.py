#!/usr/bin/env python3
"""Independent reconstruction of immutable shared definitions and local maps."""
import collections,hashlib,json,pathlib,struct
P=pathlib.Path
root=P("union-result")
r=json.loads((root/"RESULT.json").read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
assert r["status"]=="PASS" and r["scope"]=="EXACT_IMMUTABLE_CONCAT_UNION" and r["participants"]==142
g=(root/"glyph.bin").read_bytes();assert sha(g)==r["glyph_sha256"]
assert len(g)==3080 and g[:8]==b"ACERGM01"
base=[bytes([i]) for i in range(256)]
for a,b in struct.iter_unpack("<HH",g[8:]):
    assert a<len(base) and b<len(base)
    base.append(base[a]+base[b])
assert len(base)==len(set(base))==1024
def play(blob):
    pos=0
    def take(n):
        nonlocal pos
        assert 0<=n<=len(blob)-pos
        v=blob[pos:pos+n];pos+=n;return v
    def u16():return int.from_bytes(take(2),"little")
    assert take(8)==b"COLUN001" and take(32)==hashlib.sha256(g).digest()
    pool=[]
    for _ in range(u16()):
        a,b=take(2);assert a and b
        pool.append((take(a),take(b)))
    assert pool==sorted(set(pool))
    assert u16()==142
    counts=collections.Counter();values=collections.Counter();hashes=[];total=0
    for _ in range(142):
        exp=base.copy();ids={v:i for i,v in enumerate(exp)};sizes=[];pairs=[];seen=set()
        depth=take(1)[0];assert depth<=16
        for _ in range(depth):
            n=u16();assert 1<=n<=512;sizes.append(n);bound=len(exp)
            for _ in range(n):
                j=u16();assert j<len(pool) and j not in seen;seen.add(j);counts[j]+=1
                a,b=pool[j];assert a in ids and b in ids
                ia,ib=ids[a],ids[b];assert ia<bound and ib<bound
                v=a+b;assert len(v)<=160 and v not in ids
                pairs.append((ia,ib));ids[v]=len(exp);exp.append(v);values[v]+=1
        assert len(exp)<=2048
        bank=b"ACERIX16"+hashlib.sha256(g).digest()+struct.pack("<H",depth)
        bank+=b"".join(struct.pack("<H",n) for n in sizes)
        bank+=b"".join(struct.pack("<HH",a,b) for a,b in pairs)
        hashes.append(sha(bank));total+=len(bank)
    assert pos==len(blob) and len(counts)==len(pool)
    return {"bank_sha256":hashes,"operation_occurrences":sum(counts.values()),"unique_ordered_operations":len(counts),"redundant_operation_occurrences":sum(n-1 for n in counts.values()),"operation_multiplicity_histogram":{str(k):v for k,v in collections.Counter(counts.values()).items()},"unique_expansions":len(values),"expansion_occurrences":sum(values.values()),"redundant_expansion_occurrences":sum(n-1 for n in values.values()),"full_bank_bytes":total,"union_bundle_bytes":len(blob),"net_bank_bytes_saved":total-len(blob)}
for arm in ("g1","isolated","exchange"):
    b=(root/(arm+".union")).read_bytes();a=r["results"][arm]
    assert sha(b)==a["bundle_sha256"]
    x=play(b);assert all(a[k]==v for k,v in x.items())
    assert x["operation_occurrences"]-x["unique_ordered_operations"]==x["redundant_operation_occurrences"]
    for bad in (b[:-1],b+b"x"):
        try:play(bad)
        except AssertionError:pass
        else:raise AssertionError("invalid union accepted")
r["independent_exact_bank_reconstructions"]=426
r["negative_rejections"]=6
P("UNION-PLAY.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("UNION_PLAY|"+json.dumps({"status":"PASS","exact_banks":426,"negative_rejections":6,"new_generation_one":r["new_generation_one"],"results":{a:{k:v for k,v in x.items() if k!="bank_sha256"} for a,x in r["results"].items()}},sort_keys=True),flush=True)
