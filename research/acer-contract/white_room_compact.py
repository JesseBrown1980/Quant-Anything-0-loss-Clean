#!/usr/bin/env python3
"""Lossless structural compaction of the actual nine-batch HBP ledger.
Shared IX pool is charged once. No original receipt text needed for decoding.
Only independent archive SHA witnesses are retained; reproducible fields and
hash-chain links are regenerated. Integer-only, no new compression engine.
"""
import hashlib,json,pathlib,struct,sys
P=pathlib.Path
W=P("work")
MAGIC=b"WRSTATE1"
ARMS=("frequency","length","g3","feedback","feedback_length")
ROUNDS=9
def sha(b):return hashlib.sha256(b).hexdigest()
def parse(b):
    previous="0"*64
    rows=[]
    for line in b.decode().splitlines():
        body,claimed=line.rsplit("|event_hash=",1)
        row,prev=body.rsplit("|prev_event_hash=",1)
        assert prev==previous and sha(body.encode())==claimed
        previous=claimed
        tag,*fields=row.split("|")
        d=dict(x.split("=",1) for x in fields)
        assert d["json"]=="0"
        rows.append((tag,d))
    assert len(rows)==45
    return rows
def bank(poolblob,ids):
    pairs=list(struct.iter_unpack("<HH",poolblob[44:2092]))
    assert len(set(ids))==len(ids) and all(0<=i<512 for i in ids)
    return poolblob[:40]+struct.pack("<HH",len(ids),0)+b"".join(struct.pack("<HH",*pairs[i]) for i in ids)
def seal(lines,tag,fields):
    prev=lines[-1].rsplit("|event_hash=",1)[1] if lines else "0"*64
    row=tag+"|"+"|".join(f"{k}={v}" for k,v in fields.items())+"|json=0"
    body=row+"|prev_event_hash="+prev
    lines.append(body+"|event_hash="+sha(body.encode()))
def unpack(data):
    assert len(data)>32 and hashlib.sha256(data[:-32]).digest()==data[-32:]
    b=memoryview(data[:-32]);pos=0
    def take(n):
        nonlocal pos
        assert pos+n<=len(b)
        x=bytes(b[pos:pos+n]);pos+=n;return x
    assert take(8)==MAGIC
    pool=take(4140)
    assert pool[:8]==b"ACERIX01" and struct.unpack_from("<HH",pool,40)==(512,512)
    pairs=list(struct.iter_unpack("<HH",pool[44:2092]))
    assert len(set(pairs))==512 and all(max(p)<1024 for p in pairs)
    sources=[take(32).hex() for _ in range(ROUNDS)]
    assert len(set(sources))==ROUNDS
    output={}
    for arm in ARMS:
        expected_sha=take(32).hex()
        ids=[];seen=set();lines=[]
        for n,source in enumerate(sources):
            before,winner=struct.unpack("<IB",take(5))
            assert winner<=4
            trials=[]
            for slot in range(4):
                i,gain=struct.unpack("<Hi",take(6));witness=take(32).hex()
                assert i<512 and i not in seen
                seen.add(i);trials.append((i,gain,witness))
            best=min(((-g,i,k) for k,(i,g,_) in enumerate(trials) if g>0),default=None)
            assert winner==(best[2] if best else 4)
            for k,(i,gain,witness) in enumerate(trials):
                a,z=pairs[i];cost=before-gain;assert cost>=0
                verdict="KEEP" if k==winner else "COMPACT" if gain<=0 else "HOLD"
                seal(lines,"WR_TRIAL",{"exposure":n+1,"part":n,"source":source,"candidate":i,
                    "a":a,"b":z,"before":sha(bank(pool,ids)),"candidate_bank":sha(bank(pool,ids+[i])),
                    "cost":cost,"gain":gain,"archive_sha256":witness,"verdict":verdict})
            if winner<4:ids.append(trials[winner][0])
            after=before-(trials[winner][1] if winner<4 else 0)
            seal(lines,"WR_FREEZE",{"exposure":n+1,"part":n,"winner":trials[winner][0] if winner<4 else "none",
                "cost":after,"bank":sha(bank(pool,ids))})
        raw=("\n".join(lines)+"\n").encode()
        assert sha(raw)==expected_sha
        assert len(parse(raw))==45
        output[arm]=(raw,bank(pool,ids))
    assert pos==len(b)
    return output

def pack():
    pool=(W/"IX.bin").read_bytes()
    assert len(pool)==4140
    source=json.loads((W/"STREAM-FINAL.json").read_text())
    assert source["training_parts"]==list(range(9))
    sources=source["training_sha256"];assert len(set(sources))==9
    body=bytearray(MAGIC+pool+b"".join(bytes.fromhex(x) for x in sources))
    expected={}
    for arm in ARMS:
        raw=(W/f"STREAM-{arm}.hbp").read_bytes()
        frozen=(W/f"STREAM-{arm}.bin").read_bytes()
        record=source["arms"][arm]
        assert sha(frozen)==record["bank_sha256"] and len(raw)==record["ledger_bytes"]
        rows=parse(raw)
        body.extend(bytes.fromhex(sha(raw)))
        for n in range(ROUNDS):
            chunk=rows[n*5:n*5+5]
            assert [x[0] for x in chunk]==["WR_TRIAL"]*4+["WR_FREEZE"]
            ts=[x[1] for x in chunk[:4]];fr=chunk[4][1]
            assert all(int(t["part"])==n and int(t["exposure"])==n+1 and t["source"]==sources[n] for t in ts)
            before=int(ts[0]["cost"])+int(ts[0]["gain"])
            assert all(int(t["cost"])+int(t["gain"])==before for t in ts)
            winner=next((k for k,t in enumerate(ts) if t["candidate"]==fr["winner"]),4)
            assert (winner==4)==(fr["winner"]=="none")
            body.extend(struct.pack("<IB",before,winner))
            for t in ts:
                body.extend(struct.pack("<Hi",int(t["candidate"]),int(t["gain"])))
                body.extend(bytes.fromhex(t["archive_sha256"]))
        expected[arm]={"ledger_bytes":len(raw),"ledger_sha256":sha(raw),"bank_bytes":len(frozen),"bank_sha256":sha(frozen)}
    archive=bytes(body)+hashlib.sha256(body).digest()
    decoded=unpack(archive)
    for arm,(raw,frozen) in decoded.items():
        assert raw==(W/f"STREAM-{arm}.hbp").read_bytes()
        assert frozen==(W/f"STREAM-{arm}.bin").read_bytes()
    P("WR-COMPACT.bin").write_bytes(archive)
    total=sum(v["ledger_bytes"]+v["bank_bytes"] for v in expected.values())
    r={"scope":"STRUCTURAL_COMPACTION_COMPLETE_NINE_BATCH_LEDGER","original_ledger_and_bank_bytes":total,
      "compact_bytes":len(archive),"compact_sha256":sha(archive),"shared_pool_bytes":len(pool),
      "decoder_source_bytes":P(__file__).stat().st_size,"arms":expected,"status":"PACKED_PENDING_INDEPENDENT_REPLAY"}
    P("WR-COMPACT-PACK.json").write_text(json.dumps(r,sort_keys=True)+"\n")
    print("WR_COMPACT_PACK|"+json.dumps(r,sort_keys=True))

def replay():
    data=P("WR-COMPACT.bin").read_bytes();r=json.loads(P("WR-COMPACT-PACK.json").read_text())
    assert sha(data)==r["compact_sha256"] and len(data)==r["compact_bytes"]
    output=unpack(data);root=P("reconstructed");root.mkdir()
    for arm,(raw,frozen) in output.items():
        e=r["arms"][arm]
        assert sha(raw)==e["ledger_sha256"] and len(raw)==e["ledger_bytes"]
        assert sha(frozen)==e["bank_sha256"] and len(frozen)==e["bank_bytes"]
        (root/f"STREAM-{arm}.hbp").write_bytes(raw)
        (root/f"STREAM-{arm}.bin").write_bytes(frozen)
    for offset in (0,32,len(data)//2,len(data)-1):
        bad=bytearray(data);bad[offset]^=1
        try:unpack(bad)
        except AssertionError:pass
        else:raise AssertionError("tamper accepted")
    r.update({"status":"PASS","exact_ledgers":5,"exact_banks":5,"exact_hbp_rows":225,
      "tamper_held":4,"external_ledger_bytes":0,"reconstructed_ledger_bytes":sum(len(v[0]) for v in output.values()),
      "gain_bytes":r["original_ledger_and_bank_bytes"]-len(data)})
    P("WR-COMPACT-ACCEPT.json").write_text(json.dumps(r,sort_keys=True)+"\n")
    print("WR_COMPACT_ACCEPT|"+json.dumps(r,sort_keys=True))
if __name__=="__main__":
    if sys.argv[1]=="pack":pack()
    elif sys.argv[1]=="replay":replay()
    else:raise SystemExit("invalid command")
