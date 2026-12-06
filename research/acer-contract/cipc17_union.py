#!/usr/bin/env python3
"""Exact collective-union audit of independently accepted participant catalogs.

This measures reuse of immutable CONCAT operations, not equality of adaptive
predictors. Preserve all participant identities, local addresses and ordered
operands. Compare materialized definitions with a shared content-addressed pool.
"""
import collections, hashlib, json, pathlib, struct
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
def require(x):
    if not x:raise ValueError("collective identity mismatch")
def foundation(g):
    require(len(g)==3080 and g[:8]==b"ACERGM01")
    exp=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",g[8:]):
        require(a<len(exp) and b<len(exp))
        exp.append(exp[a]+exp[b])
    require(len(exp)==1024 and len(set(exp))==1024)
    return exp
def parse(g,bank):
    require(bank[:8]==b"ACERIX16" and bank[8:40]==hashlib.sha256(g).digest() and len(bank)>=42)
    n=struct.unpack_from("<H",bank,40)[0];require(n<=16 and len(bank)>=42+2*n)
    counts=struct.unpack_from("<"+"H"*n,bank,42)
    require(all(1<=c<=512 for c in counts) and sum(counts)<=1024 and len(bank)==42+2*n+4*sum(counts))
    exp=foundation(g);ops=[];levels=[];pos=42+2*n
    for count in counts:
        bound=len(exp);level=[]
        for _ in range(count):
            a,b=struct.unpack_from("<HH",bank,pos);pos+=4
            require(a<bound and b<bound)
            left,right=exp[a],exp[b];value=left+right
            require(len(value)<=160 and value not in exp)
            key=(left,right)
            ops.append(key);exp.append(value);level.append(key)
        levels.append(level)
    return exp,ops,levels
def audit(g,banks):
    # Ordered operands are exact bytes: no hash-only equality assumption.
    parsed=[parse(g,b) for b in banks]
    ops=[set(p[1]) for p in parsed]
    counts=collections.Counter(k for row in ops for k in row)
    values=collections.Counter(v for exp,_,_ in parsed for v in exp[1024:])
    require(all(len(x)==len(p[1]) for x,p in zip(ops,parsed)))
    pool=sorted(counts)
    refs={k:i for i,k in enumerate(pool)}
    # Compact test representation: shared ordered operand byte pairs plus
    # per-catalog ordered level references. Encode all lengths explicitly.
    require(len(pool)<65536 and all(len(x)<=160 for k in pool for x in k))
    bundle=bytearray(b"COLUN001"+hashlib.sha256(g).digest()+struct.pack("<H",len(pool)))
    for a,b in pool:bundle.extend(bytes((len(a),len(b)))+a+b)
    bundle.extend(struct.pack("<H",len(banks)))
    for _,_,levels in parsed:
        bundle.extend(bytes([len(levels)]))
        for level in levels:
            bundle.extend(struct.pack("<H",len(level)))
            for k in level:bundle.extend(struct.pack("<H",refs[k]))
    # Independently parse serialized pool and reconstruct all original banks,
    # preserving both operand order and local addressing.
    pos=0
    def take(n):
        nonlocal pos
        require(n>=0 and pos+n<=len(bundle))
        b=bytes(bundle[pos:pos+n]);pos+=n;return b
    def u16():return struct.unpack("<H",take(2))[0]
    require(take(8)==b"COLUN001" and take(32)==hashlib.sha256(g).digest())
    recovered=[]
    for _ in range(u16()):
        a,b=take(2);require(a and b)
        recovered.append((take(a),take(b)))
    require(recovered==pool and u16()==len(banks))
    for original in banks:
        exp=foundation(g);ids={v:i for i,v in enumerate(exp)}
        depth=take(1)[0];sizes=[];pairs=[]
        for _ in range(depth):
            count=u16();sizes.append(count);bound=len(exp)
            for _ in range(count):
                key=u16();require(key<len(recovered))
                a,b=recovered[key];require(a in ids and b in ids)
                i,j=ids[a],ids[b];require(i<bound and j<bound)
                v=a+b;require(v not in ids and len(v)<=160)
                pairs.append((i,j));ids[v]=len(exp);exp.append(v)
        rebuilt=b"ACERIX16"+hashlib.sha256(g).digest()+struct.pack("<H",depth)
        rebuilt+=b"".join(struct.pack("<H",n) for n in sizes)
        rebuilt+=b"".join(struct.pack("<HH",a,b) for a,b in pairs)
        require(rebuilt==original)
    require(pos==len(bundle))
    n=sum(counts.values());unique=len(counts);redundant=sum(v-1 for v in counts.values())
    require(n-unique==redundant)
    result={"participants":len(banks),"operation_occurrences":n,"unique_ordered_operations":unique,"redundant_operation_occurrences":redundant,"unique_expansions":len(values),"expansion_occurrences":sum(values.values()),"redundant_expansion_occurrences":sum(v-1 for v in values.values()),"operation_multiplicity_histogram":dict(sorted(collections.Counter(counts.values()).items())),"full_bank_bytes":sum(map(len,banks)),"union_bundle_bytes":len(bundle),"exact_bank_reconstructions":len(banks),"bundle_sha256":sha(bundle),"adaptive_state_reuse_claim":False,"runtime_speedup_measured":False}
    result["bank_sha256"]=[sha(b) for b in banks]
    result["net_bank_bytes_saved"]=result["full_bank_bytes"]-result["union_bundle_bytes"]
    return result,bytes(bundle)
root=P("accepted-population");r=json.loads((root/"RESULT.json").read_text())
proof=json.loads(P("accepted-play/PARTICIPANT-PLAY.json").read_text())
require(r["status"]=="PASS" and r["scope"]=="142_INDEPENDENT_CATALOGS_SELECTIVE_EXCHANGE")
require(proof["status"]=="PASS" and proof["exact"]==284 and proof["participants"]==142)
g=(root/"glyph.bin").read_bytes();require(sha(g)==r["glyph_sha256"])
require(sha((root/"INPUT.json").read_bytes())==r["input_manifest_sha256"])
m=json.loads((root/"INPUT.json").read_text());require([x["id"] for x in m["participants"]]==list(range(142)))
g1={x["id"]:x for x in r["history"] if x["generation"]==1}
require(set(g1)==set(range(142)))
out=P("union-result");out.mkdir();results={}
for arm in ("g1","isolated","exchange"):
    banks=[]
    for i in range(142):
        b=(root/f"{i:03}-{arm}.bank").read_bytes()
        expected=g1[i]["bank_sha256"] if arm=="g1" else next(x["bank_sha256"] for x in r["rows"] if x["id"]==i and x["arm"]==arm)
        require(sha(b)==expected);banks.append(b)
    rec,bundle=audit(g,banks)
    (out/(arm+".union")).write_bytes(bundle);results[arm]=rec
    print("COLLECTIVE_UNION|"+json.dumps({"arm":arm,**rec},sort_keys=True),flush=True)
new_ops=collections.Counter();new_values=collections.Counter()
for i in range(142):
    _,ops,_=parse(g,(root/f"{i:03}-g1.bank").read_bytes())
    n=g1[i]["admissions"];require(0<=n<=len(ops))
    if n:
        new_ops.update(ops[-n:]);new_values.update(a+b for a,b in ops[-n:])
require(sum(new_ops.values())==sum(x["admissions"] for x in g1.values()))
require([{"sha256":sha(v),"votes":new_values[v]} for v in sorted(new_values,key=lambda v:(-new_values[v],sha(v)))]==r["donor_pool"])
new={"admitted_occurrences":sum(new_ops.values()),"unique_ordered_operations":len(new_ops),"redundant_operation_occurrences":sum(v-1 for v in new_ops.values()),"unique_expansions":len(new_values),"redundant_expansion_occurrences":sum(v-1 for v in new_values.values())}
source=collections.Counter(x["source_sha256"] for x in m["participants"])
samples={k:collections.Counter(x["samples"][k]["sha256"] for x in m["participants"]) for k in ("g1","g2","validation","test")}
summary={"status":"PASS","scope":"EXACT_IMMUTABLE_CONCAT_UNION","participants":142,"distinct_source_bodies":len(source),"source_duplicate_occurrences":sum(v-1 for v in source.values()),"sample_duplicate_occurrences":{k:sum(v-1 for v in c.values()) for k,c in samples.items()},"results":results,"new_generation_one":new,"accepted_result_sha256":sha((root/"RESULT.json").read_bytes()),"acceptance_sha256":sha(P("accepted-play/PARTICIPANT-PLAY.json").read_bytes()),"glyph_sha256":sha(g),"privacy_information_gain_measured":False,"complexity_class_claim":False}
(out/"RESULT.json").write_text(json.dumps(summary,sort_keys=True,indent=2)+"\n")
(out/"glyph.bin").write_bytes(g)
