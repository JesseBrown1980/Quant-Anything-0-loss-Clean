"""CR03: experimental frozen descriptor predictors; not historical inverse formulas."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib, hmac, struct, sys
TRAIN=['/usr/share/common-licenses/Apache-2.0','/usr/share/common-licenses/GPL-1','/usr/share/common-licenses/MPL-1.1']
TEST=['/usr/share/doc/'+p+'/copyright' for p in ['bash','coreutils','git','grep','openssl','python3','sed','tar']]
KEY=hashlib.sha256(b'CR03 public fixture key only').digest()
SIZES=(1,255,32,8160)
H=struct.Struct('>4sBI32s32s')
def sha(b):return hashlib.sha256(b).digest()
def q8(raw):
    p=[0]*1024
    for i,b in enumerate(raw):
        h=(i*2654435761)&0xffffffff;p[h&1023]+= -b if h&0x80000000 else b
    m=max(map(abs,p));t=bytearray();s=bytearray(128);z=bytearray();hist=[0]*256
    for j,x in enumerate(p):
        q=(254*x+m)//(2*m) if m else 0;t.append(q&255)
        if x<0:s[j//8]|=1<<(j%8)
        a=abs(x);k=15
        if a and a*10**9>=m:
            k=0
            while k<15 and (a<<(k+1))<=m:k+=1
        z.append(k);hist[q+128]+=1
    return bytes(t+s+z)+struct.pack('<256I',*hist)
def features(q,n):
    for i in range(n):
        h=(i*2654435761)&0xffffffff;j=h&1023;flip=h>>31
        t=q[j] if q[j]<128 else q[j]-256
        a=127+(-t if flip else t)
        b=16*((((q[1024+j//8]>>(j%8))&1)^flip))+q[1152+j]
        yield (0,a,b,32*a+b)
def train(raws):
    counts=[defaultdict(Counter) for _ in SIZES]
    for raw in raws:
        for v,ks in zip(raw,features(q8(raw),len(raw))):
            for d,k in zip(counts,ks):d[k][v]+=1
    def mode(c,default):return min(c,key=lambda x:(-c[x],x)) if c else default
    base=mode(counts[0][0],0)
    return b'QB03'+b''.join(bytes(mode(d[k],base) for k in range(n)) for d,n in zip(counts,SIZES))
def tables(bank):
    if bank[:4]!=b'QB03' or len(bank)!=4+sum(SIZES):raise ValueError('bank')
    out=[];p=4
    for n in SIZES:out.append(bank[p:p+n]);p+=n
    return out
def predict(bank,q,n,mode):
    t=tables(bank)[mode-1];return bytes(t[k[mode-1]] for k in features(q,n))
def residual(raw,pred):
    bits=bytearray((len(raw)+7)//8);r=bytearray()
    for i,(x,y) in enumerate(zip(raw,pred)):
        if x!=y:bits[i//8]|=1<<(i%8);r.append(x^y)
    return bytes(bits+r),len(r)
def seal(x):return x+hmac.digest(KEY,x,'sha256')
def archive(raw,bank,mode,body,q):return seal(H.pack(b'QR03',mode,len(raw),sha(bank),sha(raw))+q+body)
def play(rec,bank):
    if len(rec)<H.size+3232 or not hmac.compare_digest(rec[-32:],hmac.digest(KEY,rec[:-32],'sha256')):raise ValueError('tag')
    magic,mode,n,bh,rh=H.unpack_from(rec);q=rec[H.size:H.size+3200];s=rec[H.size+3200:-32]
    if magic!=b'QR03' or not 0<=mode<=4 or not 0<n<=65536 or bh!=sha(bank):raise ValueError('header')
    if mode==0:raw=s
    else:
        m=(n+7)//8;bits=s[:m];r=s[m:]
        if len(bits)!=m or (n%8 and bits[-1]>>(n%8)) or sum(x.bit_count() for x in bits)!=len(r) or 0 in r:raise ValueError('residual')
        raw=bytearray(predict(bank,q,n,mode));j=0
        for i in range(n):
            if bits[i//8]&(1<<(i%8)):raw[i]^=r[j];j+=1
        raw=bytes(raw)
    if len(raw)!=n or sha(raw)!=rh or q8(raw)!=q:raise ValueError('restore')
    return raw
def run():
    tr=[Path(p).read_bytes() for p in TRAIN];te=[Path(p).read_bytes() for p in TEST]
    assert not set(map(sha,tr))&set(map(sha,te))
    for p,b in zip(TRAIN+TEST,tr+te):print('SOURCE',p,len(b),sha(b).hex())
    bank=train(tr);print('BANK',len(bank),sha(bank).hex());tot=[0]*5;selected=0;neg=0;wins=Counter();h=hashlib.sha256();rawtotal=0
    for p,raw in zip(TEST,te):
        q=q8(raw);choices=[archive(raw,bank,0,raw,q)];hits=[]
        for mode in range(1,5):
            r,k=residual(raw,predict(bank,q,len(raw),mode));hits.append(len(raw)-k);choices.append(archive(raw,bank,mode,r,q))
        for i,b in enumerate(choices):
            assert play(b,bank)==raw;tot[i]+=len(b);h.update(b+raw)
            for x,bk in [(b[:-1],bank),(b[:80]+bytes([b[80]^1])+b[81:],bank),(b,bank[:-1]+bytes([bank[-1]^1]))]:
                try:play(x,bk)
                except ValueError:neg+=1
                else:raise AssertionError('bad accepted')
        winner=min(range(5),key=lambda i:(len(choices[i]),i));wins[winner]+=1;selected+=len(choices[winner]);rawtotal+=len(raw)
        print('HOLDOUT',p,len(raw),'hits',hits,'archives',[len(b) for b in choices],'winner',winner)
    # Two exact descriptor collisions, independent of the trained bank.
    a=bytes([1,2,3,4]);b=bytes([2,4,6,8]);assert a!=b and q8(a)==q8(b)
    a=bytearray(1025);b=bytearray(1025);a[0]=1;a[1024]=1
    # Determine sign relation and construct distinct equal signed projections.
    same=((1024*2654435761)&0x80000000)==0
    if same:a[0]=2;a[1024]=0;b[0]=1;b[1024]=1
    assert a!=b and q8(a)==q8(b)
    print('TOTAL',rawtotal,tot,'selected',selected,'bank',len(bank),'key',len(KEY),'source',Path(__file__).stat().st_size,'neg',neg,'wins',dict(wins),'sha',h.hexdigest(),'collisions',2)
if __name__=='__main__':run()
