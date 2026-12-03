#!/usr/bin/env python3
"""Export remaining original neural inference weights using audited Q16 reader."""
import hashlib, pathlib, runpy, struct, sys
W=pathlib.Path("work/weights")
sys.argv=["extract_weights.py","acer",str(W)]
env=runpy.run_path("research/gnn-residual/extract_weights.py")
extract=env["extract"]
tensor=env["tensor"]
for name,p in sorted(env["names"].items()):
    if name.startswith("gslgnn"): continue
    state=extract(p)
    items=[]
    def linear(k,rows,cols,graph=False):
        items.extend(tensor(state,k+(".lin.weight" if graph else ".weight"),(rows,cols)))
        items.extend(tensor(state,k+".bias",(rows,)))
    linear("conv1",64,6,True)
    linear("conv2",64,64,True)
    if name.startswith("baseline"):
        kind=0
        linear("edge_classifier.0",64,128)
        linear("edge_classifier.2",1,64)
    elif name.startswith("prototype"):
        kind=1
        linear("edge_projection.0",64,128)
        linear("edge_projection.2",64,64)
        items.extend(tensor(state,"prototypes",(2,3,64)))
    else:
        kind=2
        linear("edge_mlp.0",64,128)
        linear("classifier.0",32,64)
        linear("classifier.3",2,32)
        # Contrastive projection head is training-only for default forward.
        for key,shape in [("projection_head.0.weight",(64,64)),("projection_head.0.bias",(64,)),
                          ("projection_head.2.weight",(64,64)),("projection_head.2.bias",(64,))]:
            tensor(state,key,shape)
    data=b"Q16L0121"+bytes([kind])+struct.pack("<"+"i"*len(items),*items)
    target=W/(name+".q16")
    target.write_bytes(data)
    print(f"L012_BANK|name={name}|kind={kind}|weights={len(items)}|bytes={len(data)}|sha256={hashlib.sha256(data).hexdigest()}",flush=True)
