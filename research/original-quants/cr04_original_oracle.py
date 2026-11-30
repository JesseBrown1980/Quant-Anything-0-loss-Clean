# CR04: hosted replay of compact serialization using the pinned original trainer.
from pathlib import Path
import importlib.machinery, importlib.util, hashlib, hmac, struct, sys
from collections import Counter
import cr03 as c
src=Path(__file__).parent/'recovered/glyph_hyperstack_first_floor_v1.py.reference.txt'
loader=importlib.machinery.SourceFileLoader('glyph',str(src))
spec=importlib.util.spec_from_loader('glyph',loader);g=importlib.util.module_from_spec(spec);loader.exec_module(g)
H=struct.Struct('>4sBII32s32s')
def pack(ts,w,e=None):
    a=k=0;o=bytearray()
    for t in ts:
        x,z=(t,w) if e is None or (t<1024 and t!=e) else ((e<<5)|(31 if t==e else t-1024),15)
        assert 0<=x<1<<z
        a=(a<<z)|x;k+=z
        while k>=8:k-=8;o.append(a>>k);a&=(1<<k)-1
    if k:o.append(a<<(8-k))
    return bytes(o)
def unpack(b,w,n,e=None):
    a=int.from_bytes(b,'big');k=8*len(b);o=[]
    for _ in range(n):
        if k<w:raise ValueError('truncated')
        k-=w;t=(a>>k)&((1<<w)-1)
        if e is not None and t==e:
            if k<5:raise ValueError('escape truncated')
            k-=5;x=(a>>k)&31;t=e if x==31 else 1024+x
        o.append(t)
    if k>=8 or a&((1<<k)-1):raise ValueError('padding')
    return o
def transform(raw,pred,m,q):
    return raw if m==2 else bytes(a^b for a,b in zip(raw,c.predict(pred,q,len(raw),1 if m==3 else 4)))
def apply(raw,rs):
    t=g.behcs1024_encode(raw)['glyphs']
    for r in rs:t,_=g._replace_pair(t,(r['left'],r['right']),r['new_id'])
    return t
def rules_bytes(rs):return bytes([len(rs)])+b''.join(struct.pack('>HHH',r['new_id'],r['left'],r['right']) for r in rs)
def freeze(tr):
    pred=c.train(tr);rules=[];esc=[]
    for m in (2,3,4):
        raw=b''.join(transform(x,pred,m,c.q8(x)) for x in tr)
        z=g._train_cube('CR04-'+str(m),raw,g.CANONICAL_SEATS[0],30,1)
        assert z['restore'] and all(p['measurement_restore'] for p in z['passes'])
        rs=z['accepted_merges'];rules.append(rs);ct=Counter(z['final_tokens'])
        esc.append(min(range(1024),key=lambda x:(ct[x],x)))
    b=b'GB04'+struct.pack('>H',len(pred))+pred+b''.join(rules_bytes(rs) for rs in rules)
    return b,b+struct.pack('>3H',*esc)
def parse(b,escape):
    if b[:4]!=b'GB04':raise ValueError('bank magic')
    n=int.from_bytes(b[4:6],'big');pred=b[6:6+n];c.tables(pred);pos=6+n;rs=[]
    for _ in range(3):
        if pos>=len(b):raise ValueError('bank len')
        k=b[pos];pos+=1
        if k>30 or pos+6*k>len(b):raise ValueError('bank rules')
        r=[]
        for i,(j,a,d) in enumerate(struct.iter_unpack('>HHH',b[pos:pos+6*k])):
            if j!=1024+i or max(a,d)>=j:raise ValueError('bank dag')
            r.append(dict(new_id=j,left=a,right=d))
        pos+=6*k;rs.append(r)
    if len(b)!=pos+(6 if escape else 0):raise ValueError('bank trailing')
    esc=struct.unpack('>3H',b[pos:]) if escape else ()
    if any(x>=1024 for x in esc):raise ValueError('escape')
    return pred,rs,esc
def seal(raw,bank,m,q,s,k):
    a=H.pack(b'GR04',m,len(raw),k,c.sha(bank),c.sha(raw))+q+s
    return a+hmac.digest(c.KEY,a,'sha256')
def play(a,bank):
    if len(a)<H.size+3232 or not hmac.compare_digest(a[-32:],hmac.digest(c.KEY,a[:-32],'sha256')):raise ValueError('tag')
    magic,m,n,k,bh,rh=H.unpack_from(a);q=a[H.size:H.size+3200];s=a[H.size+3200:-32]
    if magic!=b'GR04' or m>7 or not 0<n<=65536 or bh!=c.sha(bank):raise ValueError('header')
    pred,rs,esc=parse(bank,m>=5)
    if m==0:
        if k!=n:raise ValueError('raw count')
        raw=s
    else:
        if k>4*((n+4)//5):raise ValueError('token bound')
        j=m-5 if m>=5 else m-2
        r=[] if m==1 else rs[j]
        t=unpack(s,10 if m==1 or m>=5 else 11,k,esc[j] if m>=5 else None)
        lengths=[1]*1024
        for v in r:lengths.append(lengths[v['left']]+lengths[v['right']])
        if any(x>=len(lengths) for x in t) or sum(lengths[x] for x in t)!=4*((n+4)//5):raise ValueError('expansion')
        b=g._expand_tokens(t,r);pad=g.behcs1024_decode(dict(orig_len=5*((n+4)//5),glyphs=b))
        if any(pad[n:]):raise ValueError('pad')
        raw=pad[:n]
        if m in (3,4,6,7):raw=transform(raw,pred,m-3 if m>=5 else m,q)
    if len(raw)!=n or c.sha(raw)!=rh or c.q8(raw)!=q:raise ValueError('restore')
    return raw
def evaluate(bank,bank2,docs):
    pred,rs,esc=parse(bank2,True);tot=[0]*8;streams=[0]*8;sel=[0,0];neg=0;hh=[hashlib.sha256(),hashlib.sha256()]
    for name,raw in docs:
        assert 0<len(raw)<=65536
        q=c.q8(raw);choices=[(bank,seal(raw,bank,0,q,raw,len(raw)),len(raw))]
        ts=g.behcs1024_encode(raw)['glyphs'];b=pack(ts,10)
        choices.append((bank,seal(raw,bank,1,q,b,len(ts)),len(b)))
        for m in (2,3,4,5,6,7):
            j=m-5 if m>=5 else m-2;bk=bank2 if m>=5 else bank
            ts=apply(transform(raw,pred,j+2,q),rs[j]);b=pack(ts,10 if m>=5 else 11,esc[j] if m>=5 else None)
            choices.append((bk,seal(raw,bk,m,q,b,len(ts)),len(b)))
        for i,(bk,a,n) in enumerate(choices):
            assert play(a,bk)==raw;tot[i]+=len(a);streams[i]+=n;hh[int(i>=5)].update(a+raw)
            for bad in (a[:-1],a[:80]+bytes([a[80]^1])+a[81:]):
                try:play(bad,bk)
                except ValueError:neg+=1
                else:raise AssertionError('bad accepted')
        sel[0]+=min(len(x[1]) for x in choices[:5]);sel[1]+=min(len(choices[i][1]) for i in (0,5,6,7))
        print('CR04_CASE',name,len(raw),c.sha(raw).hex(),[x[2] for x in choices],flush=True)
    print('CR04_TOTAL',sum(len(raw) for _,raw in docs),tot,streams,sel,'bank',len(bank),len(bank2),'negative',neg,'sha',[x.hexdigest() for x in hh],flush=True)
    return tot,streams,sel,[x.hexdigest() for x in hh]
def main():
    tr=[Path(p).read_bytes() for p in c.TRAIN];bank,bank2=freeze(tr)
    print('CR04_BANK',c.sha(bank).hex(),c.sha(bank2).hex(),flush=True)
    docs=[(p,Path(p).read_bytes()) for p in c.TEST]
    expected=['06319d84c3e5ed096036f6a9310a030c7e84e50dff2b8a6792285c83ec0ada73','3a63d4b11a7ba4c1c17175072ea28e07b0f80c7bc1ca042b27431fe65a14755b','263a2b847e1809cb78c2379802f090117888995d3f7773e030d2a7ebd80db3ec','42d9b4d610396b1e8d1303dcb9487af3f5a2d2709623cf03a04cf76acdf6c5e3','6a7da622fe0637a334d2a8fc470852d2ffb77d9a2b2f930f854e32a41ad6ef35','5b274dbb44b28a54b795b9471c07ab045054d6b8a86273cb9feb632b6fd2760d','719320e425e8e6da53a55e0fcfa2f2ed9b1332cea16abd65321bd651b2a88568','a0a44d41b2a045eb5946a8952487151cfa6ff0cd080bbf4b2eec220751d23024']
    v=evaluate(bank,bank2,docs)
    if c.sha(bank).hex()=='3d06622cfebabc7924c7c49a1be401c3ff2fa4f840dbe41c76da070f5dc24f12' and [c.sha(raw).hex() for _,raw in docs]==expected:
        assert v[0]==[96668,96682,99580,99185,99666,94180,93933,94291]
        assert v[2]==[96556,93913]
        assert v[3]==['d1f7a7b3bfacef44a3107c0909a7769ca93e177f96fec7730118ede7e0fc40b6','4bf070dcaa54deca14b3873cf8669c2303fead6aa7a1c2139f68ace9621f9bb7']
        print('LOCAL_RECEIPT_PARITY_PASS')
    else:print('LOCAL_CORPUS_MISMATCH_NO_PARITY_CLAIM')
    if len(sys.argv)>1:
        import zipfile
        for p in sys.argv[1:]:
            with zipfile.ZipFile(p) as z:
                name=Path(p).stem
                with z.open(name) as f:
                    # Nonoverlapping samples from the first 1 MiB; frozen bank from licenses.
                    ds=[]
                    for i in range(16):
                        raw=f.read(65536)
                        if not raw:break
                        ds.append((name+':'+str(i*65536),raw))
                    evaluate(bank,bank2,ds)
if __name__=='__main__':main()
