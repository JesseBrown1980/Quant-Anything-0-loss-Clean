#!/usr/bin/env python3
"""Original glyph inventor, bounded 768 merges for the actual BEHCS-1024 IDs.
Train only on first 10 MB of authenticated partition 00; no source body persisted.
Original train() is unchanged; only its configured merge limit is set.
"""
import hashlib,json,pathlib,runpy,struct,subprocess,sys,os
work=pathlib.Path("work")
old=dict(x.split("=",1) for x in pathlib.Path("input/RESULT.hbp").read_text().strip().split("|")[1:] if "=" in x)
for name,key in (("rooms.bin","rooms_sha256"),("stubs.bin","stubs_sha256")):
    with open("input/"+name,"rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==old[key]
rd,wr=os.pipe()
with open(work/"train-source.log","w") as log:
    p=subprocess.Popen(["work/asolaria_codex","unpack","work/key.raw","2","input/rooms.bin","/dev/fd/"+str(wr)],pass_fds=(wr,),stdout=log)
    os.close(wr)
    h=hashlib.sha256();size=0
    with os.fdopen(rd,"rb") as f:
        sample=f.read(10000000);h.update(sample);size+=len(sample)
        while b:=f.read(4*1024*1024):h.update(b);size+=len(b)
    assert p.wait()==0
assert len(sample)==10000000 and size==int(old["raw_bytes"])==500000000 and h.hexdigest()==old["raw_sha256"]
sys.argv=["glyph_invent.py","not-read","10000000","unused"]
g=runpy.run_path("original-glyph/crown-codec/glyph-enwik9/glyph_invent.py")
g["train"].__globals__["MAXM"]=768
merges=g["train"](sample)
assert len(merges)==768
exp=[bytes([i]) for i in range(256)]
wire=bytearray(b"ACERGM01")
for i,(a,b) in enumerate(merges):
    assert 0<=a<256+i and 0<=b<256+i
    exp.append(exp[a]+exp[b]);wire.extend(struct.pack("<HH",a,b))
assert len(exp)==1024
p=work/"GLYPH-MERGES.bin";p.write_bytes(wire)
# Bind content features to the learned expansion, preserving original glyph
# IDs, group labels and PID identity. The original glyph JSON is unchanged.
alphabet=pathlib.Path("acer/alphabet-1024.json")
assert hashlib.sha256(alphabet.read_bytes()).hexdigest()=="d23028c8f62a5e90bebb6f563569ee4d60d5607b87d56fe987f282a96d1f3cc3"
bank=bytearray((work/"glyphs.bin").read_bytes());assert bank[:8]==b"GLYPH102" and len(bank)==8+65*1024
for i,x in enumerate(exp):
    pos=8+i*65+33
    bank[pos:pos+32]=hashlib.sha256(x).digest()
(work/"glyphs.bin").write_bytes(bank)
# Verify native tokenization against original reference on an actual
# bounded training sample plus all byte values, including whitespace.
test=sample[:65520]+bytes(range(256))*5
ranks=g["make_ranks"](merges);cache={};tokens=[]
for m in g["WORD_RE"].finditer(test):tokens.extend(g["tokenize_word"](m.group(),ranks,cache))
assert b"".join(exp[x] for x in tokens)==test
(work/"glyph-smoke.bin").write_bytes(test)
(work/"glyph-reference.bin").write_bytes(struct.pack("<"+"H"*len(tokens),*tokens))
print(f"GLYPH_INVENTION|source_part=00|train_bytes={len(sample)}|source_sha256={old['raw_sha256']}|train_sha256={hashlib.sha256(sample).hexdigest()}|merges={len(merges)}|alphabet=1024|dictionary_bytes={len(wire)}|dictionary_sha256={hashlib.sha256(wire).hexdigest()}|max_expansion_bytes={max(map(len,exp))}|reference_tokens={len(tokens)}|raw_archive=0|ephemeral_smoke_bytes={len(test)}")
