#!/usr/bin/env python3
"""Discover public, revision-pinned GGUFs owned by the connected HF account.
No arbitrary third-party repositories and no credentials in receipts.
"""
import json,pathlib
from huggingface_hub import HfApi,hf_hub_url
P=pathlib.Path
api=HfApi(token=False)
owner="Jessedbrown"
base=json.loads(P(__file__).with_name("cipc02_gguf_manifest.json").read_text())["files"]
known={x["sha256"] for x in base}
repos=[]
rows=[]
seen=set()
for kind,listing in (("model",api.list_models(author=owner)),("dataset",api.list_datasets(author=owner))):
    for item in listing:
        rid=item.id
        assert rid.split("/")[0].casefold()==owner.casefold()
        info=api.repo_info(rid,repo_type=kind,token=False)
        rev=info.sha
        assert isinstance(rev,str) and len(rev)==40
        gated=bool(getattr(info,"gated",False))
        repos.append({"repo":rid,"type":kind,"revision":rev,"gated":gated})
        for f in api.list_repo_tree(rid,repo_type=kind,revision=rev,recursive=True,token=False):
            if not getattr(f,"path","").lower().endswith(".gguf") or not hasattr(f,"size"):continue
            lfs=getattr(f,"lfs",None)
            digest=getattr(lfs,"sha256",None)
            blob=getattr(f,"blob_id",None)
            assert isinstance(f.size,int) and f.size>=4
            assert (digest and len(digest)==64) or (blob and len(blob)==40)
            identity=("sha256:"+digest) if digest else ("git-sha1:"+blob)
            label=(rid+"/"+f.path).upper()
            reason="candidate"
            if gated:reason="gated"
            elif digest in known:reason="existing-48"
            elif "WIKIPEDIA" in label or "WIKI10" in label or "ENWIKI" in label or "FABLE" in label:reason="holdout-quarantine"
            rows.append({"repo":rid,"type":kind,"revision":rev,"path":f.path,"bytes":f.size,
                         "lfs_sha256":digest,"git_blob":blob,"identity":identity,"status":reason,
                         "url":hf_hub_url(rid,f.path,repo_type=kind,revision=rev)})
rows.sort(key=lambda r:(r["repo"].casefold(),r["type"],r["path"]))
quarantine={r["identity"] for r in rows if r["status"]=="holdout-quarantine"}
for r in rows:
    if r["status"]!="candidate":continue
    if r["identity"] in quarantine:r["status"]="holdout-alias";continue
    if r["identity"] in seen:r["status"]="duplicate"
    else:seen.add(r["identity"])
totals={}
for r in rows:
    c=totals.setdefault(r["status"],{"files":0,"bytes":0})
    c["files"]+=1;c["bytes"]+=r["bytes"]
out=P("expanded-inventory");out.mkdir()
result={"owner":owner,"public_only":True,"revision_pinned":True,"repos":repos,"files":rows,"totals":totals,
        "holdout_scope":"Exact known SHA identities plus name-based quarantine; related model leakage not ruled out."}
(out/"HF-GGUF-INVENTORY.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
print("HF_GGUF_INVENTORY|"+json.dumps({"repos":len(repos),"totals":totals},sort_keys=True),flush=True)
assert rows,"No GGUF records returned"
