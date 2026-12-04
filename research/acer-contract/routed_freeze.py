#!/usr/bin/env python3
"""Physically serialize three matched packages with the verified IX runtime.
Routing uses PR61's fixed unigram rule on the prefix only, including mixed
domain negative controls. The standalone player never invokes the router.
"""
import hashlib,json,pathlib,struct,subprocess,tarfile,io,time
from white_room_fast_router import W,PINS,ORDER,PROBE,N,fields
from routed_play import HEAD,ROW,MAGIC,digest,manifest
HERE=pathlib.Path(__file__).resolve().parent
ARMS=("routed","inherited","union")

def generated(domain,b):
    out=bytearray();i=0
    while len(out)<N:
        if domain=="code":
            line=f"impl Store{i%59} {{ pub fn get_{i}(&self, n: u32) -> u32 {{ (n ^ {i%109}) + {b+i%29} }} }}\n"
        else:
            line=f"zone={i%41};seq={i};phase={b};reading={(i*83+b*31)%100019};valid={(i+b)%2};channel={i%13}\n"
        out.extend(line.encode());i+=1
    return bytes(out[:N])

def inputs():
    rows=[]
    for i,p in enumerate((12,13,17)):
        raw=(W/f"stream-{p:02}.bin").read_bytes();assert len(raw)==7*N
        rows.extend([(f"wiki-{p}-seventh-MB",raw[6*N:]),
                     (f"code-{i}",generated("code",i)),
                     (f"table-{i}",generated("table",i))])
    for i in range(3):
        a,b=rows[i*3+1][1],rows[i*3+2][1]
        # Deliberate prefix/suffix distribution mismatch. Retain the exact
        # fixed routing policy rather than using the known generator labels.
        rows.append((f"mixed-{i}",a[:PROBE]+b[PROBE:] if i%2==0 else b[:PROBE]+a[PROBE:]))
    assert len(rows)==12 and len({digest(b) for _,b in rows})==12
    return rows

def route(prefix,paths):
    p=W/"package-probe.bin";p.write_bytes(prefix)
    args=[str(W/"ix-route"),"route",str(W/"FROZEN-MERGES.bin"),str(p),*map(str,paths)]
    t=time.monotonic_ns();a=subprocess.run(args,text=True,capture_output=True,check=True).stdout
    elapsed=time.monotonic_ns()-t;p.unlink()
    h,*lines=a.splitlines();f=fields(h)
    assert f["source_sha256"]==digest(prefix).hex() and f["tokenizations"]==f["frames"]
    assert len(lines)==len(ORDER)==int(f["banks"])
    scores=[]
    for i,line in enumerate(lines):
        r=fields(line);assert int(r["index"])==i and r["bank_sha256"]==PINS[ORDER[i]][1] and r["inverse"]=="EXACT"
        scores.append(int(r["unigram_proxy"]))
    return min(range(len(scores)),key=lambda i:(scores[i],i)),scores,elapsed

def encode(path,raw):
    e=subprocess.run([str(W/"ix"),"encode",str(W/"FROZEN-MERGES.bin"),str(path)],input=raw,capture_output=True,check=True,timeout=30)
    arc=e.stdout
    assert arc[:8]==b"ASIXPL01" and arc[40:72]==digest(path.read_bytes())
    return arc

def tarwrite(path,files):
    with tarfile.open(path,"w",format=tarfile.USTAR_FORMAT) as t:
        for name,b in sorted(files.items()):
            h=tarfile.TarInfo(name);h.size=len(b);h.mode=0o755 if name=="ix" else 0o644
            h.mtime=0;h.uid=h.gid=0;t.addfile(h,io.BytesIO(b))

def main():
    paths=[W/PINS[n][0] for n in ORDER]
    for n,p in zip(ORDER,paths):assert digest(p.read_bytes()).hex()==PINS[n][1]
    glyph=(W/"FROZEN-MERGES.bin").read_bytes();exe=(W/"ix").read_bytes()
    player=(HERE/"routed_play.py").read_bytes()
    shared={"glyph.bin":glyph,"ix":exe,"routed_play.py":player}
    rows=inputs();total=digest(b"".join(raw for _,raw in rows))
    selections=[];payloads={};records=[]
    for i,(label,raw) in enumerate(rows):
        prefix,suffix=raw[:PROBE],raw[PROBE:]
        idx,scores,ns=route(prefix,paths)
        selections.append(idx)
        # Freeze the decision before any suffix encoding.
        records.append({"label":label,"raw_bytes":len(raw),"raw_sha256":digest(raw).hex(),
          "prefix_sha256":digest(prefix).hex(),"selected":ORDER[idx],"scores":scores,"route_ns":ns,
          "decision_sha256":digest(struct.pack("<B",idx)+digest(prefix)+digest(paths[idx].read_bytes())).hex()})
        pa=encode(paths[0],prefix)
        for k in sorted({0,ORDER.index("union"),idx}):
            payloads[i,k]=(pa,encode(paths[k],suffix))
    results={}
    for arm in ARMS:
        ids=list(range(len(paths))) if arm=="routed" else [0] if arm=="inherited" else [0,ORDER.index("union")]
        bank_bytes=[paths[k].read_bytes() for k in ids];files=dict(shared)
        for i,b in enumerate(bank_bytes):files[f"bank-{i:02}.bin"]=b
        table=bytearray(HEAD.pack(MAGIC,len(ids),len(rows),digest(glyph),digest(exe),digest(player),total))
        table.extend(b"".join(digest(b) for b in bank_bytes))
        routes=[]
        for i,(_,raw) in enumerate(rows):
            k=selections[i] if arm=="routed" else ids[-1]
            a,b=payloads[i,k];idx=ids.index(k);routes.append(idx)
            table.extend(ROW.pack(len(raw),PROBE,idx,digest(raw),digest(a),digest(b)))
            files[f"part-{i:03}.prefix"]=a;files[f"part-{i:03}.suffix"]=b
        files["routes.bin"]=bytes(table);assert len(manifest(bytes(table))[-1])==len(rows)
        path=W/f"ROUTED-{arm}.tar";tarwrite(path,files)
        duplicate=W/"reproducible.tar";tarwrite(duplicate,files)
        assert path.read_bytes()==duplicate.read_bytes();duplicate.unlink()
        logical=sum(map(len,files.values()))
        results[arm]={"package_bytes":path.stat().st_size,"package_sha256":digest(path.read_bytes()).hex(),
          "member_bytes":logical,"tar_overhead_bytes":path.stat().st_size-logical,
          "payload_bytes":sum(len(b) for n,b in files.items() if n.startswith("part-")),
          "bank_bytes":sum(map(len,bank_bytes)),"manifest_bytes":len(table),"routes":routes}
    receipt={"scope":"PHYSICAL_ROUTED_IX_PACKAGE_BUILD_NOT_INDEPENDENT_ACCEPTANCE","raw_bytes":sum(len(b) for _,b in rows),
      "raw_sha256":total.hex(),"records":records,"arms":results,"decoder_bytes":len(exe),
      "decoder_sha256":digest(exe).hex(),"dictionary_bytes":len(glyph),"player_source_bytes":len(player),
      "all_router_banks_in_routed_package":True,"decoder_router_bytes":0,"decoder_training_seed_bytes":0,
      "package_reproducibility_checks":3,"prefix_mismatch_controls":3,"synthetic_code_and_table":True}
    (W/"ROUTED-BUILD.json").write_text(json.dumps(receipt,sort_keys=True)+"\n")
    print("ROUTED_BUILD|"+json.dumps(receipt,sort_keys=True),flush=True)
if __name__=="__main__":main()
