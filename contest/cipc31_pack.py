#!/usr/bin/env python3
"""Pack only essential payload and exact machinery. Accepted inputs are construction-only."""
import hashlib,json,lzma,os,pathlib,shutil,struct
from cipc31_bootstrap import MAGIC,NAMES,sha,digest
P=pathlib.Path
def load(p):return json.loads(P(p).read_text())
def dump(p,o):P(p).write_text(json.dumps(o,sort_keys=True,indent=2)+"\n")
r=P("recipe");p=P("resumed")
recipe=load(r/"RECIPE.json");proof=load("recipe-play/RESULT.json");body=load("checkpoint-play/RESULT.json")
assert proof["status"]=="PASS" and proof["exact_original_frozen_members"]==6
assert body["status"]=="PASS" and body["exact_source"] and body["exact_reference_wire"]
assert recipe["rows"]==proof["rows"] and recipe["counter_sha256"]==sha(r/"counter")
assert body["reference_wire_sha256"]==sha(p/"complete.wire") and body["runtime_sha256"]==sha(p/"checkpoint")
assert body["key_sha256"]==recipe["rows"][1]["key_sha256"]
out=P("root");out.mkdir()
shutil.copyfile("contest/cipc31_bootstrap.py",out/"bootstrap.py")
paths=[r/NAMES[0],r/NAMES[1],r/"counter",p/"checkpoint",p/"complete.wire"]
entries=[];payload=[]
for name,path in zip(NAMES,paths):
    raw=path.read_bytes();z=lzma.compress(raw,preset=6)
    mode,data=("xz",z) if len(z)<len(raw) else ("raw",raw)
    entries.append(dict(name=name,bytes=len(raw),sha256=digest(raw),codec=mode,packed_bytes=len(data),packed_sha256=digest(data)))
    payload.append(data)
for e,row in zip(entries[:2],recipe["rows"][:2]):assert e["sha256"]==row["retained_sha256"]
# The descriptors preserve all original source identities. The body receipt is
# authenticated verification metadata, not an external lookup dependency.
meta=dict(version=1,entries=entries,populations=recipe["rows"],population_descriptors=[load(r/(a+".json")) for a in ("W","A","WA")],body=body)
m=json.dumps(meta,sort_keys=True,separators=(",",":")).encode();packed=lzma.compress(m,preset=6)
with (out/"crown2.codex").open("wb") as f:
    f.write(MAGIC+struct.pack("<II",len(packed),len(m))+hashlib.sha256(m).digest()+packed)
    for b in payload:f.write(b)
assert set(x.name for x in out.iterdir())=={"bootstrap.py","crown2.codex"}
root_bytes=sum(x.stat().st_size for x in out.iterdir())
baseline=proof["recipe_member_bytes"]+entries[3]["bytes"]+entries[4]["bytes"]+(p/"EXPECT.json").stat().st_size
receipt=dict(status="FROZEN",scope="COMPLETE_STATISTICAL_FREEZES_AND_BOUNDED_BODY_ROOT",entries=entries,root_bytes=root_bytes,bootstrap_bytes=(out/"bootstrap.py").stat().st_size,codex_bytes=(out/"crown2.codex").stat().st_size,codex_sha256=sha(out/"crown2.codex"),bootstrap_sha256=sha(out/"bootstrap.py"),comparison_separate_cipc30_recipe_plus_body_bytes=baseline,saved_vs_separate=baseline-root_bytes,excluded_restart_state_and_history_bytes=body["restart_state_and_history_xz_bytes"],original_body_bytes=body["total"],host_runtime_excluded=True)
P("freeze-receipt").mkdir();dump("freeze-receipt/RESULT.json",receipt)
with open(os.environ["GITHUB_OUTPUT"],"a") as f:
    for name in ("bootstrap_sha256","codex_sha256","root_bytes"):f.write(f"{name}={receipt[name]}\n")
print("CROWN2_ROOT_FREEZE|"+json.dumps(receipt,sort_keys=True),flush=True)
