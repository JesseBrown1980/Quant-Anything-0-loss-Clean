#!/usr/bin/env python3
"""Verify frozen plans against accepted Brown maps; independently verify powers.
Append-only receipt chain; duplicate rounds are rejected, scopes never summed
across unlike units. SHA binds canonical record bytes, not a signature.
"""
import hashlib,json,pathlib,struct,sys
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(r):return json.dumps(r,sort_keys=True,separators=(",",":")).encode()
def read(p):return json.loads(p.read_text())
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
def root_hash(p):return sha(p.read_bytes())
def require(x):
    if not x:raise ValueError("invalid round evidence")
def header(raw,magic,w,n):
    require(raw[:8]==magic and raw[8]==w)
    ln,ct=struct.unpack_from("<HH",raw,9)
    require(ln==n and 0<ct<=1600)
    return ct
def chain_add(chain,row):
    require(all(x["record"]["round"]!=row["round"] for x in chain))
    require(row["status"]=="PASS")
    previous=chain[-1]["hash"] if chain else "0"*64
    record={"previous":previous,"record":row}
    record["hash"]=sha(canonical(record))
    chain.append(record)
def chain_verify(chain):
    check=[]
    for item in chain:chain_add(check,item["record"])
    require(check==chain)
def native_metrics(path,mode):
    lines=[l for l in path.read_text().splitlines() if l.startswith("ROUND_JUMP|")]
    require(len(lines)==1)
    d=dict(x.split("=",1) for x in lines[0].split("|")[1:])
    require(d.pop("mode")==mode and d.pop("status")=="PASS")
    return {k:int(v) for k,v in d.items()}
def verify():
    src=P("accepted-brown");a=P("accepted-brown-play/BROWN-PLAY.json")
    cert=read(a);require(cert["status"]=="PASS" and cert["pairs"]==38400 and cert["centers"]==20320)
    one=P("round-one");two=P("round-two")
    coords=centers=cycles=retained=outbytes=mod80=mod81=0;checks=0;small_checks=0
    for rec in cert["results"]:
        w,n=rec["width"],rec["symbols"];d=w*n;stem=f"{w}-{n}"
        raw=(src/(stem+".bin")).read_bytes();require(sha(raw)==rec["sha256"])
        ct=header(raw,b"BROWN020",w,n);require(ct==rec["centers"])
        plan=(one/(stem+".plan")).read_bytes()
        j80=(one/(stem+".jump")).read_bytes();j81=(two/(stem+".jump")).read_bytes()
        require(header(plan,b"CYCLE021",w,n)==ct)
        require(header(j80,b"JUMP0021",w,n)==header(j81,b"JUMP0021",w,n)==ct)
        require(len(raw)==len(j80)==len(j81)==13+2*d*ct+4800)
        require(raw[-4800:]==plan[-4800:]==j80[-4800:]==j81[-4800:])
        pos=13;lengths=set();localcycles=0
        for i in range(ct):
            old=struct.unpack_from("<"+"H"*d,raw,13+2*d*i)
            x=struct.unpack_from("<"+"H"*d,j80,13+2*d*i)
            y=struct.unpack_from("<"+"H"*d,j81,13+2*d*i)
            nc=struct.unpack_from("<H",plan,pos)[0];pos+=2
            require(0<nc<=d);localcycles+=nc;seen=set();last=-1
            for _ in range(nc):
                m=struct.unpack_from("<H",plan,pos)[0];pos+=2
                require(0<m<=d)
                c=struct.unpack_from("<"+"H"*m,plan,pos);pos+=2*m
                require(c[0]==min(c)>last and len(set(c))==m and not seen.intersection(c))
                last=c[0];seen.update(c);lengths.add(m)
                require(all(0<=j<d for j in c))
                s=pow(3,80,m);t=pow(3,81,m)
                for h,j in enumerate(c):
                    require(old[j]==c[(h+1)%m] and x[j]==c[(h+s)%m] and y[j]==c[(h+t)%m])
            require(seen==set(range(d)) and all(y[j]==x[x[x[j]]] for j in range(d)))
            # Distinct powering algorithm for predeclared first/last/stride samples.
            if i==0 or i==ct-1 or i%97==0:
                p=old
                for _ in range(80):p=tuple(p[p[p[j]]] for j in range(d))
                require(p==x)
                q=tuple(range(d))
                for _ in range(27):q=tuple(old[j] for j in q)
                p=old
                for _ in range(3):p=tuple(p[p[p[j]]] for j in range(d))
                require(p==q);small_checks+=1
            checks+=2
        require(pos==len(plan)-4800)
        coords+=ct*d;centers+=ct;cycles+=localcycles;retained+=len(plan);outbytes+=len(j80)
        mod80+=80*len(lengths);mod81+=81*len(lengths)
    expected={"centers":centers,"cycles":cycles,"coordinates":coords,"retained_plan_bytes":retained,"output_bytes":outbytes}
    m1=native_metrics(one/"ROUND.log","freeze");m2=native_metrics(two/"ROUND.log","play")
    require(m1==dict(expected,modulo_steps=mod80,plan_builds=centers))
    require(m2==dict(expected,modulo_steps=mod81,plan_builds=0))
    require(centers==20320 and checks==40640)
    chain=[]
    for mode,path,k,m in (("freeze",one,80,m1),("play",two,81,m2)):
        row={"round":"CIPC21-"+mode,"status":"PASS","scope":"FROZEN_BROWN_PERMUTATION_POWER","source_brown_receipt_sha256":root_hash(a),"artifact_manifest_sha256":root_hash(path/"SHA256SUMS"),"exponent_power_of_three":k,"metrics":m,"baseline_plan_builds":centers,"avoided_plan_builds":centers-m["plan_builds"],"direct_coordinate_updates_counterfactual":str(coords*3**k),"actual_coordinate_output_assignments":coords,"wall_clock_speedup_measured":False}
        if mode=="play":row["inherited_plan_manifest_sha256"]=root_hash(one/"SHA256SUMS")
        chain_add(chain,row)
    chain_verify(chain)
    for mutated in ([chain[0],chain[0]], [chain[1],chain[0]]):
        try:chain_verify(mutated)
        except ValueError:pass
        else:raise ValueError("bad ledger accepted")
    r={"status":"PASS","scope":"TWO_ROUND_EXACT_CYCLE_PLAN_REUSE","rounds":chain,"head":chain[-1]["hash"],"cumulative_plan_builds":centers,"cumulative_baseline_plan_builds":2*centers,"cumulative_avoided_plan_builds":centers,"retained_plan_bytes":retained,"independently_checked_center_powers":checks,"alternate_cubing_checks":small_checks,"ledger_negative_controls":2,"accounting":"Plan construction counts are comparable only within this fixed workload. Retained plans charged once; output and artifact bytes separate. Direct microscopic work is theoretical, not elapsed time. Source authentication and verification still have costs."}
    dump(P("ROUND-LEDGER.json"),r)
    print("ROUND_LEDGER|"+json.dumps({k:v for k,v in r.items() if k!="rounds"},sort_keys=True),flush=True)
if __name__=="__main__":verify()
