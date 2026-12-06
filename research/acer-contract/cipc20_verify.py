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
# Independent implementation of six lane actions and canonical orbit.
import itertools,struct
lanes=((0,1,2),(2,0,1),(1,2,0),(0,2,1),(2,1,0),(1,0,2))
assert set(lanes)==set(itertools.permutations(range(3)))
def transform(p,t):
    q=inv(t)
    return tuple(q[p[t[i]]] for i in range(len(p)))
root=P("brown-result");results=[]
for w in (6,8,10,12):
    for n in (3,6,12,21,60,63):
        count=w*n;raw=(root/f"{w}-{n}.bin").read_bytes()
        assert raw[:8]==b"BROWN020" and raw[8]==w
        length,num=struct.unpack_from("<HH",raw,9);assert length==n and num>0
        pos=13;pool=[]
        for _ in range(num):
            p=struct.unpack_from("<"+"H"*count,raw,pos);pos+=2*count
            assert sorted(p)==list(range(count));pool.append(p)
        assert len(set(pool))==num
        t=[tuple((3*(i//w//3)+s[(i//w)%3])*w+i%w for i in range(count)) for s in lanes]
        base=[canonical(a,w,n) for a in range(40)]
        seen=set();exact=set();identity=0
        for a in base:
            for b in base:
                original=tuple(a[i] for i in b)
                exact.add(original);identity+=original==tuple(range(count))
                j,s=struct.unpack_from("<HB",raw,pos);pos+=3
                assert j<num and s<6 and transform(pool[j],t[s])==original
                assert pool[j]==min(transform(original,u) for u in t)
                if j not in seen:assert j==len(seen);seen.add(j)
        assert pos==len(raw) and len(seen)==num
        baseline=13+1600*count*2
        exact_bytes=13+len(exact)*count*2+3200
        results.append({"width":w,"symbols":n,"pairs":1600,"exact_maps":len(exact),"centers":num,"direct_bytes":baseline,"exact_pool_bytes":exact_bytes,"shadow_bytes":len(raw),"identity_pairs":identity,"sha256":hashlib.sha256(raw).hexdigest()})
assert len(results)==24
for x in itertools.product((-1,0,1),repeat=3):
    s=sum(x);d=[3*v-s for v in x]
    assert sum(d)==0 and all((s+v)%3==0 for v in d)
    assert tuple((s+v)//3 for v in d)==x
r={"status":"PASS","scope":"S3_CONJUGACY_OF_FIXED_CONTEXT_BIT_PERMUTATIONS","contexts":24,"pairs":38400,"balanced_triples":27,"results":results}
for k in ("exact_maps","centers","direct_bytes","exact_pool_bytes","shadow_bytes","identity_pairs"):r[k]=sum(x[k] for x in results)
P("BROWN-PLAY.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
print("BROWN_PLAY|"+json.dumps({k:v for k,v in r.items() if k!="results"},sort_keys=True),flush=True)
