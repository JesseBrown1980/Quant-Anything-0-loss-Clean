#!/usr/bin/env python3
"""Pack exact original checkpoint tensors for native integer inference.
Original alphabet IDs and glyph UTF-8 fingerprints are distinct from data packing.
"""
import pathlib,sys,runpy,hashlib,json,struct
root=pathlib.Path("acer")
out=pathlib.Path("work/weights");out.mkdir(parents=True,exist_ok=True)
sys.argv=["extract_weights.py",str(root),str(out)]
env=runpy.run_path("research/gnn-residual/extract_weights.py")
extract=env["extract"]
for p in sorted((root/"models").glob("*.pt")):
    if p.name.startswith("gslgnn"):continue
    state=extract(p);values=[];used=set()
    def take(key,shape):
        dims,v=state[key];assert dims==shape,(key,dims,shape)
        assert key not in used;used.add(key);values.extend(v)
    def linear(k,rows,cols):
        take(k+".weight",(rows,cols));take(k+".bias",(rows,))
    linear("conv1.lin",64,6);linear("conv2.lin",64,64)
    if p.name.startswith("baseline"):
        kind=0;linear("edge_classifier.0",64,128);linear("edge_classifier.2",1,64)
    elif p.name.startswith("prototype"):
        kind=1;linear("edge_projection.0",64,128);linear("edge_projection.2",64,64);take("prototypes",(2,3,64))
    else:
        assert p.name.startswith("contrastive")
        kind=2;linear("edge_mlp.0",64,128);linear("projection_head.0",64,64);linear("projection_head.2",64,64);linear("classifier.0",32,64);linear("classifier.3",2,32)
    assert used==set(state)
    target=out/(p.name+".q16")
    target.write_bytes(b"ACERQ160"+bytes([kind])+struct.pack("<"+"i"*len(values),*values))
    print(f"GLYPH_MODEL_BANK|file={p.name}|family={kind}|parameters={len(values)}|sha256={hashlib.sha256(target.read_bytes()).hexdigest()}|all_tensors=1")
a=root/"alphabet-1024.json";assert hashlib.sha256(a.read_bytes()).hexdigest()=="d23028c8f62a5e90bebb6f563569ee4d60d5607b87d56fe987f282a96d1f3cc3"
j=json.loads(a.read_text());g=j["glyphs"];assert len(g)==len(set(g))==1024
blocks=[255]*1024
for i,block in enumerate(j["blocks"].values()):
    lo,hi=block["range"]
    for k in range(lo,hi+1):
        assert blocks[k]==255;blocks[k]=i
assert 255 not in blocks
# Same original caller contract: first six SHA bytes / 255, using the glyph
# as source content and an explicitly adapted stable glyph PID.
with open("work/glyphs.bin","wb") as f:
    f.write(b"GLYPH102")
    for i,glyph in enumerate(g):
        f.write(bytes([blocks[i]]))
        f.write(hashlib.sha256(("BEHCS-GLYPH-"+str(i)).encode()).digest())
        f.write(hashlib.sha256(glyph.encode("utf-8")).digest())
print("GLYPH_FEATURES|glyphs=1024|blocks=41|features=6|binding=ORIGINAL_DIGEST_CALLER_ADAPTED_TO_GLYPH_PID|native_payload=NUMERIC_ID")
