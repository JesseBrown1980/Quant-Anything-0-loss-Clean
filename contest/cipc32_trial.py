#!/usr/bin/env python3
import base64,hashlib,json,lzma,os,pathlib,shutil,struct,subprocess
P=pathlib.Path
MAGIC=b"C2LAYR01";FMT="<8sBBQQ32s32s"
def sha(b):return hashlib.sha256(b).digest()
def call(*a,**kw):subprocess.run(list(map(str,a)),check=True,**kw)
base=P("root/bootstrap.py").read_bytes();original=P("root/crown2.codex").read_bytes()
engine=P("engine/checkpoint").read_bytes()
receipt=json.loads(P("accepted/RESULT.json").read_text())
assert receipt["status"]=="PASS" and receipt["codex_sha256"]==sha(original).hex()
assert receipt["root_bytes"]==len(base)+len(original)
template=P("contest/cipc32_loader.py").read_text()
def loader(with_engine):
    b64=lambda x:base64.b85encode(lzma.compress(x,preset=6)).decode("ascii")
    c=dict(BASE_PACKED=b64(base),BASE_BYTES=len(base),BASE_SHA=sha(base).hex(),BASE_CODEX_BYTES=len(original),BASE_CODEX_SHA=sha(original).hex(),ENGINE_PACKED=b64(engine) if with_engine else "",ENGINE_BYTES=len(engine) if with_engine else 0,ENGINE_SHA=sha(engine).hex() if with_engine else "")
    return template.replace('if __name__=="__main__":',"".join(f"{k}={v!r}\n" for k,v in c.items())+'\nif __name__=="__main__":').encode()
def wrap(raw,payload,codec,depth):
    return struct.pack(FMT,MAGIC,codec,depth,len(raw),len(payload),sha(raw),sha(payload))+payload
root=P("candidates");root.mkdir()
rows=[]
def save(name,boot,codex,depth,codec):
    p=root/name;p.mkdir()
    (p/"bootstrap.py").write_bytes(boot);(p/"crown2.codex").write_bytes(codex)
    row=dict(name=name,depth=depth,codec=codec,bootstrap_bytes=len(boot),codex_bytes=len(codex),total_bytes=len(boot)+len(codex),bootstrap_sha256=sha(boot).hex(),codex_sha256=sha(codex).hex())
    rows.append(row);print("CROWN_LAYER|"+json.dumps(row,sort_keys=True),flush=True)
save("base",base,original,0,"base")
save("xz",loader(False),wrap(original,lzma.compress(original,preset=6),1,1),1,"xz")
os.chmod("engine/checkpoint",0o700);boot=loader(True);previous=original
for d in range(1,4):
    P("input.bin").write_bytes(previous)
    env=dict(os.environ,CROWN_HISTORY=str(P("history.tmp").resolve()),CROWN_HISTORY_RING="16777216")
    call("./engine/checkpoint","encode","input.bin","outer.wire","cold",len(previous),env=env)
    assert not P("history.tmp").exists()
    payload=P("outer.wire").read_bytes()
    previous=wrap(previous,payload,2,d)
    save(f"crown-{d}",boot,previous,d,"crown")
    P("input.bin").unlink();P("outer.wire").unlink()
selected=min(rows,key=lambda x:(x["total_bytes"],x["depth"],x["name"]))
result=dict(status="CANDIDATES",rows=rows,selected=selected["name"],baseline_bytes=rows[0]["total_bytes"],selected_bytes=selected["total_bytes"],bytes_saved=rows[0]["total_bytes"]-selected["total_bytes"],scope="EXACT_PREDECESSOR_ROOT_CHAIN",host_runtime_excluded=True)
P("metrics").mkdir();P("metrics/RESULT.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
# Retain candidates only as test staging. The independent runner verifies all
# three layers by unwrapping the third and verifies XZ separately.
for name in ("base","xz","crown-3",selected["name"]):
    dest=P("staging")/name
    if not dest.exists():shutil.copytree(root/name,dest)
shutil.copytree("metrics","staging/metrics")
print("CROWN_LAYER_SELECT|"+json.dumps(result,sort_keys=True),flush=True)
