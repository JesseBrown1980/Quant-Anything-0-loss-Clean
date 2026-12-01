#!/usr/bin/env python3
"""Restricted state-dict reader: no torch execution, no floating arithmetic.
Only allow known tensor reconstruction and storage descriptors. Convert binary32
bits to signed Q16 integers; do not execute the model's pickle globals.
"""
import collections,hashlib,io,itertools,pathlib,pickle,struct,sys,zipfile
ROOT=pathlib.Path(sys.argv[1]);OUT=pathlib.Path(sys.argv[2]);OUT.mkdir(exist_ok=True)
registry=(ROOT/"data/checkpoints.hbp").read_text().splitlines()
names={}
for line in registry:
    if not line.startswith("CHECKPOINT|"):continue
    d=dict(x.split("=",1) for x in line.split("|")[1:] if "=" in x)
    p=ROOT/"models"/d["name"]
    assert p.stat().st_size==int(d["bytes"]) and hashlib.sha256(p.read_bytes()).hexdigest()==d["sha256"]
    names[p.name]=p
assert len(names)==9
def q16(word):
    e=(word>>23)&255;m=word&0x7fffff
    assert e!=255
    if e:m|=1<<23
    shift=(e if e else 1)-127-23+16
    n=m<<shift if shift>=0 else (m+(1<<(-shift-1)))>>(-shift)
    n=-n if word>>31 else n
    assert -(1<<31)<=n<(1<<31)
    return n
def extract(path):
    with zipfile.ZipFile(path) as z:
        p=next(n for n in z.namelist() if n.endswith("/data.pkl"));prefix=p.rsplit("/",1)[0]+"/"
        if prefix+"byteorder" in z.namelist():assert z.read(prefix+"byteorder")==b"little"
        class Reader(pickle.Unpickler):
            def find_class(self,module,name):
                if (module,name)==("collections","OrderedDict"):return collections.OrderedDict
                if (module,name)==("torch","FloatStorage"):return "f32_storage"
                if module=="torch._utils" and name in ("_rebuild_tensor_v2","_rebuild_tensor"):
                    return lambda storage,offset,size,stride,*unused:(storage,offset,size,stride)
                raise pickle.UnpicklingError("unsupported global "+module+"."+name)
            def persistent_load(self,pid):
                tag,kind,key,location,count=pid
                assert tag=="storage" and kind=="f32_storage" and str(key).isdigit()
                data=z.read(prefix+"data/"+str(key));assert len(data)==4*count
                return data
        state=Reader(io.BytesIO(z.read(p))).load()
        out={}
        for k,(data,off,shape,stride) in state.items():
            assert len(shape)==len(stride)
            vals=[]
            for ix in itertools.product(*(range(x) for x in shape)):
                i=off+sum(a*b for a,b in zip(ix,stride))
                vals.append(q16(struct.unpack_from("<I",data,4*i)[0]))
            out[k]=(tuple(shape),vals)
        return out
def tensor(state,key,shape):
    if key not in state and key.endswith(".bias"):
        key=key.replace(".bias",".lin.bias")
    assert key in state,(key,list(state))
    sh,v=state[key];assert sh==shape,(key,sh,shape)
    return v
for name in ("gslgnn_w9_3_seq47_v2.pt","gslgnn_w9_3_seq47.pt"):
    state=extract(names[name]);items=[]
    def linear(k,rows,cols,bias=True,weight=None):
        items.extend(tensor(state,weight or k+".weight",(rows,cols)))
        if bias:items.extend(tensor(state,k+".bias",(rows,)))
    linear("gsl.key_transform",32,6);linear("gsl.query_transform",32,6)
    items.extend(tensor(state,"gsl.threshold",()))
    for k,cols,bias in (("conv1",6,False),("conv2",64,False),("conv1_orig",6,True),("conv2_orig",64,True)):
        linear(k,64,cols,bias,k+".lin.weight")
    for k,rows,cols in (("edge_classifier.0",64,256),("edge_classifier.3",32,64),("edge_classifier.5",2,32)):
        linear(k,rows,cols)
    target=OUT/(name+".q16")
    target.write_bytes(b"Q16L4v01"+struct.pack("<"+"i"*len(items),*items))
    print(f"MODEL_BANK|name={name}|source_sha256={hashlib.sha256(names[name].read_bytes()).hexdigest()}|weights={len(items)}|q16_bytes={target.stat().st_size}|q16_sha256={hashlib.sha256(target.read_bytes()).hexdigest()}|float_arithmetic=0")
print("MODEL_INVENTORY|verified=9|fixed_point_l4=2|remaining_inference=7_HOLD|original_G3=WITHHELD")
