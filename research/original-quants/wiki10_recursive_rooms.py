#!/usr/bin/env python3
"""Second floor of the original reversible room codec.
No corpus access. Compare fully charged local payload; preserve floor 1.
New stubs and original stubs are checked independently. If no gain, retain only receipt.
"""
import hashlib, subprocess, pathlib, sys, time, os, shutil
ROOM=3200
part=sys.argv[1]
root=pathlib.Path("input")/part
out=pathlib.Path("derived");out.mkdir(exist_ok=True)
old=root/"rooms.bin";stubs=root/"stubs.bin"
new=out/"rooms.bin";ns=out/"stubs.bin"
back=pathlib.Path("work/replayed.rooms")
codec="work/asolaria_codex";key="work/key.raw"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def check(r,s):
    h=hashlib.sha256();n=0
    with r.open("rb") as f,s.open("rb") as g:
        while b:=f.read(ROOM):
            assert len(b)==ROOM
            x=hashlib.sha256(b).digest()[:8]
            assert g.read(8)==x
            h.update(x);n+=1
        assert not g.read(1)
    return n,h.hexdigest()
def fields(s):
    return dict(x.split("=",1) for x in s.strip().split("|")[1:] if "=" in x)
t=time.monotonic_ns()
origin=fields((root/"RESULT.hbp").read_text())
n,oldstub=check(old,stubs);oldsha=digest(old)
assert oldsha==origin["rooms_sha256"] and oldstub==origin["stubs_sha256"]
assert old.stat().st_size==int(origin["rooms_bytes"])
assert stubs.stat().st_size==int(origin["stubs_bytes"])
print(subprocess.check_output([codec,"pack",key,"2",str(old),str(new),str(ns)],text=True),flush=True)
nn,newstub=check(new,ns)
log=subprocess.check_output([codec,"unpack",key,"2",str(new),str(back)],text=True)
print(log,flush=True)
assert back.stat().st_size==old.stat().st_size and digest(back)==oldsha
# Original stubs can be regenerated exactly from decoded old room bytes.
h=hashlib.sha256()
with back.open("rb") as f:
    while b:=f.read(ROOM):
        assert len(b)==ROOM
        h.update(hashlib.sha256(b).digest()[:8])
assert h.hexdigest()==oldstub
before=old.stat().st_size+stubs.stat().st_size
after=new.stat().st_size+ns.stat().st_size
newsha=digest(new)
receipt=("W10_F2|part=%s|before_bytes=%d|candidate_bytes=%d|old_rooms_sha256=%s|old_stubs_sha256=%s|new_rooms_sha256=%s|new_stubs_sha256=%s|old_rooms=%d|new_rooms=%d|reverse=EXACT|elapsed_ns=%d"%(part,before,after,oldsha,oldstub,newsha,newstub,n,nn,time.monotonic_ns()-t))
# Charge one receipt and original manifest per selected part; shared bank already
# paid by floor 1. The same original key is required, never counted as free.
receipt_path=out/"RESULT.hbp"
candidate_total=after+len((receipt+"|admission=ACCEPT\n").encode())
admit=candidate_total<before
receipt+="|candidate_with_receipt_bytes=%d|admission=%s"%(candidate_total,"ACCEPT" if admit else "HOLD")
receipt_path.write_text(receipt+"\n")
# Check actual receipt cost and reject borderline gains.
if admit and after+receipt_path.stat().st_size>=before:
    admit=False
    receipt=receipt.replace("admission=ACCEPT","admission=HOLD")
    receipt_path.write_text(receipt+"\n")
if not admit:
    new.unlink();ns.unlink()
back.unlink()
print(receipt,flush=True)
