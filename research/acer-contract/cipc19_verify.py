#!/usr/bin/env python3
"""Independent algebraic coordinate-map construction, not native binary replay."""
import hashlib,json,pathlib,collections
P=pathlib.Path
faces=[(0,11,5),(0,5,1),(0,1,7),(0,7,10),(0,10,11),(1,5,9),(5,11,4),(11,10,2),(10,7,6),(7,1,8),(3,9,4),(3,4,2),(3,2,6),(3,6,8),(3,8,9),(4,9,5),(2,4,11),(6,2,10),(8,6,7),(9,8,1)]
def order(f):
    dist={f:0};q=collections.deque([f])
    while q:
        a=q.popleft()
        for b in range(20):
            if b not in dist and len(set(faces[a])&set(faces[b]))==2:
                dist[b]=dist[a]+1;q.append(b)
    assert len(dist)==20
    return sorted(dist,key=lambda x:(dist[x],x))
orders=[order(i) for i in range(20)]
def canonical(op,w,n):
    pos=list(range(n));bp=list(range(w))
    if op<8:
        if op&1:pos.reverse()
        if op&2:bp=bp[w//2:]+bp[:w//2]
        if op&4:bp=bp[:w//2][::-1]+bp[w//2:][::-1]
    else:
        chunk=12 if op<20 else 20
        pos=[]
        for off in range(0,n,chunk):
            k=min(n-off,chunk)
            if op<20:
                s=(op-8)%k
                local=list(range(s,k))+list(range(s))
            else:local=[i for i in orders[op-20] if i<k]
            pos.extend(off+i for i in local)
    return tuple(i*w+b for i in pos for b in bp)
def inv(p):
    q=[0]*len(p)
    for i,j in enumerate(p):q[j]=i
    return tuple(q)
root=P("coordinate-result")
m=json.loads((root/"OMEGA-INPUT.json").read_text())
assert m["status"]=="PASS" and len(m["rows"])==150
assert collections.Counter(r["domain"] for r in m["rows"])=={"Asolaria":142,"Wikipedia":8}
lengths=collections.Counter(r["bytes"] for r in m["rows"])
expected={(w,n) for w in (6,8,10,12) for n in ({0,1,2,11,12,13,19,20,21,60,61,64}|(set(lengths) if w==8 else set()))}
lines=iter((root/"MAPS.txt").read_text().splitlines());results=[];seen=set()
def nums(s):return tuple(map(int,s.split(","))) if s else ()
for line in lines:
    tag,w,n,base_count,pool_count,identity,rnq,real=line.split()
    w,n,base_count,pool_count,identity,rnq,real=map(int,(w,n,base_count,pool_count,identity,rnq,real))
    assert tag=="CONTEXT" and (w,n) in expected and (w,n) not in seen
    seen.add((w,n));assert real==(lengths[n] if w==8 else 0)
    base=[canonical(a,w,n) for a in range(40)]
    assert all(sorted(p)==list(range(w*n)) for p in base)
    assert len(set(base+[inv(p) for p in base]))==base_count
    table=[]
    for i in range(pool_count):
        row=next(lines).split(" ",2)
        assert row[:2]==["MAP",str(i)]
        p=nums(row[2] if len(row)==3 else "")
        assert sorted(p)==list(range(w*n));table.append(p)
    assert len(set(table))==len(table)
    row=next(lines).split(" ",1);assert row[0]=="PAIRS"
    idx=nums(row[1]);assert len(idx)==1600
    found={};hits=0;z=0
    for a in range(40):
        for b in range(40):
            p=tuple(base[a][i] for i in base[b])
            j=idx[a*40+b];assert 0<=j<len(table) and p==table[j]
            if p in found:assert found[p]==j;hits+=1
            else:assert j==len(found);found[p]=j
            z+=p==tuple(range(w*n))
            if a<8 and b<8:assert p==base[a^b]
    assert z==identity and rnq==64 and len(found)==pool_count
    results.append({"bits":w,"symbols":n,"base_views":80,"unique_base":base_count,"pairs":1600,"unique_pair_maps":pool_count,"equivalent_pair_reuses":hits,"identity_pairs":identity,"real_samples":real})
assert seen==expected
r={"status":"PASS","scope":"FIXED_CONTEXT_BIT_PERMUTATIONS_ONLY","contexts":len(results),"ordered_pairs":sum(x["pairs"] for x in results),"equivalent_pair_reuses":sum(x["equivalent_pair_reuses"] for x in results),"identity_pairs":sum(x["identity_pairs"] for x in results),"real_samples":sum(x["real_samples"] for x in results),"maps_sha256":hashlib.sha256((root/"MAPS.txt").read_bytes()).hexdigest(),"results":results}
P("OMEGA-COORDINATE-PLAY.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("OMEGA_COORDINATE_PLAY|"+json.dumps({k:v for k,v in r.items() if k!="results"},sort_keys=True),flush=True)
