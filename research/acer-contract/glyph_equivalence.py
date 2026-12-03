#!/usr/bin/env python3
"""Exact byte-expansion equivalence; never merge merely similar glyphs.
Encoder normalization is tested against the unchanged accepted IX decoder.
The source banks stay intact: no claim that IDs have equal predictive states.
"""
import hashlib,json,pathlib,struct,subprocess
from collections import defaultdict
W=pathlib.Path("work")
def sha(b):return hashlib.sha256(b).hexdigest()
def expansions(glyph,bank):
    assert glyph[:8]==b"ACERGM01" and len(glyph)==3080
    e=[bytes([i]) for i in range(256)]
    for a,b in struct.iter_unpack("<HH",glyph[8:]):
        assert max(a,b)<len(e);e.append(e[a]+e[b])
    assert len(e)==1024 and bank[:8]==b"ACERIX01"
    assert bank[8:40]==hashlib.sha256(glyph).digest()
    n1,n2=struct.unpack_from("<HH",bank,40)
    assert len(bank)==44+4*(n1+n2)
    pos=44
    for n in (n1,n2):
        bound=len(e)
        for _ in range(n):
            a,b=struct.unpack_from("<HH",bank,pos);pos+=4
            assert max(a,b)<bound
            e.append(e[a]+e[b]);assert len(e[-1])<=160
    return e

def build():
    p=W/"ix.rs";s=p.read_text()
    # Scope the source transformation to the IX implementation; other
    # concatenated legacy encoders have the same header-writing statement.
    marker="fn ix_run(enc:bool,"
    assert s.count(marker)==1
    prefix,ix=s.split(marker,1)
    needle="let tokens=bank.tokenize(&mut dict,&b[..n]);let mut e=OnlineEnc::new();"
    assert ix.count(needle)==1
    start="if enc{\n  out.write_all(&header)?;"
    assert ix.count(start)==1
    ix=ix.replace(start,"""if enc{
  let mut first:HashMap<&[u8],u16>=HashMap::new();
  let ids=bank.exp.iter().enumerate().map(|(i,x)|*first.entry(x.as_slice()).or_insert(i as u16)).collect::<Vec<_>>();
  out.write_all(&header)?;""",1)
    needle2="for &x in &tokens{state.put(usize::from(x),&mut e);}"
    assert ix.count(needle2)==1
    ix=ix.replace(needle2,"for &x in &tokens{state.put(usize::from(ids[usize::from(x)]),&mut e);}",1)
    s=prefix+marker+ix
    (W/"ix-equiv.rs").write_text(s)

def measure():
    glyph=(W/"FROZEN-MERGES.bin").read_bytes()
    banks=["IX-CONTROL.bin","IX.bin","STREAM-feedback.bin","STREAM-length.bin"]
    rows=[];group_rows=[]
    for name in banks:
        bank=(W/name).read_bytes();ex=expansions(glyph,bank)
        classes=defaultdict(list)
        for i,b in enumerate(ex):classes[b].append(i)
        duplicate=[ids for ids in classes.values() if len(ids)>1]
        # All members are compared byte-for-byte, not just by digest.
        for ids in duplicate:
            assert all(ex[i]==ex[ids[0]] for i in ids)
        group_rows.append({"bank":name,"ids":len(ex),"classes":len(classes),
          "duplicate_classes":len(duplicate),"aliases":len(ex)-len(classes),"groups":duplicate})
        for part in ("17","18","19"):
            raw=(W/f"stream-{part}.bin").read_bytes()
            assert len(raw)==1000000
            outputs={}
            for arm,exe in [("control","ix"),("canonical","ix-equiv")]:
                args=[str(W/exe),"encode",str(W/"FROZEN-MERGES.bin"),str(W/name)]
                enc=subprocess.run(args,input=raw,capture_output=True,check=True)
                dec=subprocess.run([str(W/"ix"),"decode",*args[2:]],input=enc.stdout,capture_output=True,check=True)
                assert dec.stdout==raw and enc.stderr.replace(b"phase=encode",b"phase=decode")==dec.stderr
                outputs[arm]=(len(enc.stdout),sha(enc.stdout))
            if not duplicate:assert outputs["control"]==outputs["canonical"]
            rows.append({"bank":name,"part":part,"source_sha256":sha(raw),
              "control_bytes":outputs["control"][0],"canonical_bytes":outputs["canonical"][0],
              "gain_bytes":outputs["control"][0]-outputs["canonical"][0],
              "archive_identical":outputs["control"][1]==outputs["canonical"][1],"exact":2})
    report={"scope":"EXACT_BYTE_EXPANSION_ALIAS_ENCODER_ONLY","classes":group_rows,
       "rows":rows,"exact_replays":sum(x["exact"] for x in rows),
       "decoder_extra_bytes":0,"encoder_original_bytes":(W/"ix").stat().st_size,
       "encoder_variant_bytes":(W/"ix-equiv").stat().st_size,"promotion":"NOT_AUTOMATIC"}
    (W/"GLYPH-EQUIV.json").write_text(json.dumps(report,sort_keys=True)+"\n")
    print("GLYPH_EQUIV|"+json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":
    import sys
    if sys.argv[1]=="build":build()
    elif sys.argv[1]=="measure":measure()
    else:raise SystemExit("unknown operation")
