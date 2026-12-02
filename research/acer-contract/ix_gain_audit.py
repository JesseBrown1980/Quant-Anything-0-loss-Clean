#!/usr/bin/env python3
"""Audit IX receipts and select compact catalogs by actual encoded cost.

Selection uses only the authenticated 10 MB training region, never holdout
partitions. Prefix/subset grid is a catalog-level ablation, not a claim of
globally optimal per-definition selection.
"""
import hashlib
import json
import pathlib
import struct
import subprocess
import sys

def fields(line):
    return dict(x.split("=", 1) for x in line.strip().split("|")[1:] if "=" in x)

def audit(receipt):
    lines = pathlib.Path(receipt).read_text().splitlines()
    seal = fields(lines[0])
    assert int(seal["exact_part_arm_replays"]) == 40
    assert len(lines) == 61
    result = {}
    seen = set()
    selections = []
    for i in range(1, len(lines), 3):
        a,b,s = map(fields, lines[i:i+3])
        assert {a["arm"], b["arm"]} == {"ix-control","ix-chain"}
        assert a["part"] == b["part"] == s["part"] and s["part"] not in seen
        seen.add(s["part"])
        selections.append(s)
        for r in (a,b):
            assert r["raw_sha256"] == s["raw_sha256"]
            assert r["reverse"] == "EXACT" and r["decoder_seed_bytes"] == "0"
            assert int(r["raw_bytes"]) == 500000000
            result.setdefault(r["arm"], []).append(r)
    assert len(seen) == 20
    previous = sum(int(s["previous_selected_bytes"]) for s in selections)
    assert previous == int(seal["previous_selected_bytes"])
    for arm, rows in sorted(result.items()):
        charges = {int(r["decoder_dictionary_prior_charge"]) for r in rows}
        assert len(charges) == 1
        assert len({r["bank_sha256"] for r in rows}) == 1
        assert len({r["dictionary_sha256"] for r in rows}) == 1
        charge = charges.pop()
        payload = sum(int(r["archive_bytes"]) for r in rows)
        # Full prior receipt retained as a conservative metadata charge.
        metadata = pathlib.Path(receipt).stat().st_size
        shared = payload + charge + metadata
        print(f"IX_SHARED|arm={arm}|parts=20|payload_bytes={payload}|one_decoder_bank_charge={charge}|receipt_bytes={metadata}|shared_estimate_bytes={shared}|standalone_before_receipts={payload+20*charge}|selected_baseline={seal['selected_bytes']}|scope=ACCOUNTING_ONLY_NOT_PACKAGED")
    for s in selections:
        if s["winner"] != "PREVIOUS":
            print("IX_ACCEPTED_ARM|" + json.dumps(s,sort_keys=True))

def parse_bank(bank):
    assert bank[:8] == b"ACERIX01" and len(bank) >= 44
    n1,n2 = struct.unpack_from("<HH",bank,40)
    assert len(bank) == 44+4*(n1+n2) and n1 <= 512 and n2 <= 512
    pairs = list(struct.iter_unpack("<HH",bank[44:]))
    assert all(max(p)<1024 for p in pairs[:n1])
    assert all(max(p)<1024+n1 for p in pairs[n1:])
    return n1,n2,pairs

def subset(bank,k1,k2):
    n1,n2,pairs = parse_bank(bank)
    assert 0<=k1<=n1 and 0<=k2<=n2
    first = pairs[:k1]
    # Level 1 IDs remain stable for prefix retention. New level 2 IDs are
    # assigned by the original decoder in the new catalog order.
    second = [p for p in pairs[n1:] if max(p)<1024+k1][:k2]
    return bank[:40]+struct.pack("<HH",len(first),len(second))+b"".join(
        struct.pack("<HH",*p) for p in first+second)

def select(work, source):
    w=pathlib.Path(work)
    source=pathlib.Path(source)
    assert source.stat().st_size==10000000
    original=(w/"IX.bin").read_bytes()
    n1,n2,_=parse_bank(original)
    assert (n1,n2)==(512,512)
    # Keep control and full catalog as mandatory arms.
    grid=[(0,0),(32,0),(64,0),(128,0),(256,0),(512,0),
          (64,64),(128,128),(256,128),(256,256),(512,128),(512,256),(512,512)]
    unique={}
    for k1,k2 in grid:
        bank=subset(original,k1,k2)
        unique.setdefault(bank,(k1,k2))
    assert subset(original,512,512)==original
    assert subset(original,0,0)==(w/"IX-CONTROL.bin").read_bytes()
    results=[]
    for bank,(k1,k2) in unique.items():
        candidate=w/"candidate-ix.bin"
        candidate.write_bytes(bank)
        arc=w/"gain-trial.arc"
        command=[str(w/"ix"),"encode",str(w/"FROZEN-MERGES.bin"),str(candidate)]
        with source.open("rb") as inp,arc.open("wb") as out:
            e=subprocess.run(command,stdin=inp,stdout=out,stderr=subprocess.PIPE,check=True)
        with arc.open("rb") as inp:
            d=subprocess.run([command[0],"decode",*command[2:]],stdin=inp,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
        assert d.stdout==source.read_bytes()
        assert e.stderr.replace(b"phase=encode",b"phase=decode")==d.stderr
        a,b,_=parse_bank(bank)
        cost=arc.stat().st_size+len(bank)
        row={"k1":a,"k2":b,"archive_bytes":arc.stat().st_size,"bank_bytes":len(bank),
             "cost_bytes":cost,"sha256":hashlib.sha256(bank).hexdigest()}
        results.append((cost,len(bank),bank,row))
        print("IX_GAIN_TRIAL|"+json.dumps(row,sort_keys=True),flush=True)
    winner=min(results,key=lambda r:(r[0],r[1],r[2]))
    control=next(r for r in results if r[3]["k1"]==r[3]["k2"]==0)
    (w/"IX-GAIN.bin").write_bytes(winner[2])
    report={"winner":winner[3],"control":control[3],"trials":len(results),
            "training_bytes":source.stat().st_size,"net_training_gain_bytes":control[0]-winner[0],
            "scope":"TRAINING_ONLY_PREFIX_SUBSET_ABLATION_HOLDOUT_UNTESTED"}
    (w/"IX-GAIN.json").write_text(json.dumps(report,sort_keys=True)+"\n")
    print("IX_GAIN_SELECT|"+json.dumps(report,sort_keys=True))

def selftest():
    b=b"ACERIX01"+bytes(32)+struct.pack("<HH",2,2)+struct.pack("<8H",1,2,3,4,1024,7,1025,8)
    assert parse_bank(subset(b,1,2))==(1,1,[(1,2),(1024,7)])
    assert parse_bank(subset(b,0,0))==(0,0,[])
    assert subset(b,2,2)==b
    print("IX_GAIN_SELFTEST|PASS")

if __name__=="__main__":
    if sys.argv[1]=="audit": audit(sys.argv[2])
    elif sys.argv[1]=="select": select(sys.argv[2],sys.argv[3])
    elif sys.argv[1]=="selftest": selftest()
    else: raise SystemExit("unknown command")
