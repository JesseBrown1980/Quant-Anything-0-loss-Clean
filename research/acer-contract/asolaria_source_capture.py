"""Public source corpus capture. Source is read as data; never executed.
Use immutable revisions; include eligible code and mathematical documents.
Keep large/binary/credential/symlink/failed items visible in a coverage ledger.
Private Drive, private GitHub and authenticated private Hub are NOT copied here.
"""
import hashlib,json,os,pathlib,re,shutil,subprocess,sys,urllib.parse,urllib.request
P=pathlib.Path
PINS={
"Algorithms-of-Asolaria":"d399d13093c7947605682da3ef769bfd8cbe9535",
"Finite-universe-Yang-mills-existence-and-mass-gap-using-HEB-C":"ad917e873e50f1c33170f599debaccd328629509",
"yang-mills-4-dimensional-continum-proof":"a1217624efa7ef4a23f31385e0a7e26f8b27fef3",
"P-NP":"b31dcee77ce992287caab3a2ddd7c3670000e185",
"The-matrix-law-essentials":"de67d265de1c460b41bb7629f9532243d175fb0f",
"ASOLARIA-UNIVERSE-SIMULATOR-with-gravity-light-time-space-color-rime-winding-drills":"f4c2e2be55cb14b5728aa15997c01b66363c3a27"}
CODE=set(".rs .py .c .h .cc .cpp .hpp .go .java .jl .r .m .wl .wls .lean .hs .ml .f90 .cu .sh .bash .js .mjs .cjs .ts .tsx .lua .wat .asm .v .sv .vhd .sage .smt2 .sql".split())
DOC=set(".md .rst .txt .tex .hbp .toml .json .jsonl .csv .tsv .ipynb .nb .pdf .docx .yaml .yml".split())
MATH=re.compile(r"algorith|math|formula|law|book|shadow|certificat|proof|theorem|quant|matrix|rime|omega|glyph|receipt|research|canon|readme|physics|wilson|gnn|behcs|operator|registry|atlas|schur|solver|trianti|freeze|play",re.I)
DENY=re.compile(r"(^|/)(\.git|node_modules|vendor|target|\.venv|\.env[^/]*|secrets?|credentials?|private[-_]?keys?|id_rsa|id_ed25519)(/|$)|password|token[-_]?exchange|recall[-_]?key|\.pem$|\.key$",re.I)
SECRET=re.compile(rb"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|(?:ghp_|gho_|github_pat_|hf_)[A-Za-z0-9_]{25,}|AIza[A-Za-z0-9_-]{35}")
LIMIT=4*1024*1024
def gh(endpoint):
 return json.loads(subprocess.check_output(["gh","api",endpoint]))
def emit(f,**row):
 f.write(json.dumps(row,sort_keys=True,ensure_ascii=True)+"\n")
def frame(f,identity,b):
 n=identity.encode("utf-8")
 f.write(b"ASOLALG1"+len(n).to_bytes(4,"little")+len(b).to_bytes(8,"little")+n+b)
def classify(path,force=False):
 s=P(path).suffix.lower()
 if DENY.search(path):return "restricted"
 if s in CODE or s in DOC and (force or MATH.search(path)):return "candidate"
 if s in {".gguf",".safetensors",".bin",".pt",".pth",".zip",".tar",".gz",".xz",".q16",".onnx",".pdf",".docx"}:return "binary"
 if P(path).name.lower() in {"license","copying","notice"}:return "candidate"
 return "other"
def roster():
 pages=json.loads(subprocess.check_output(["gh","api","--paginate","--slurp","users/JesseBrown1980/repos?type=owner&sort=full_name&per_page=100"]))
 rows=[]
 for r in sorted((x for page in pages for x in page if not x["private"]),key=lambda x:x["full_name"].lower()):
  rows.append({"repo":r["full_name"],"ref":r["default_branch"],"scope":"public_default"})
 for name,rev in PINS.items():rows.append({"repo":"JesseBrown1980/"+name,"ref":rev,"scope":"mandatory_pin"})
 rows.extend([{"repo":"JesseBrown1980/yang-mills-4-dimensional-continum-proof","ref":"672ce2ba84806029143368460423266ff9806568","scope":"draft_not_proved"},{"repo":"JesseBrown1980/P-NP","ref":"e6751edeee405be41ab1185395286f1031f48920","scope":"research_control"}])
 P("inventory").mkdir(exist_ok=True)
 P("inventory/roster.json").write_text(json.dumps(rows,indent=2))
 print("ASOLARIA_ROSTER|public_default="+str(len(rows)-len(PINS)-2)+"|mandatory_revisions="+str(len(PINS)+2)+"|json=0")
def shard(idx):
 rows=json.loads(P("inventory/roster.json").read_text());P("capture").mkdir(exist_ok=True)
 count=total=hold=repos=0;seen=set()
 with P("capture/coverage.jsonl").open("w") as ledger,P("capture/curriculum.bin").open("wb") as out:
  for row in rows[idx::20]:
   repo=row["repo"];ref=row["ref"];base=dict(row)
   try:
    rev=gh("repos/"+repo+"/commits/"+urllib.parse.quote(ref,safe=""))["sha"];base["revision"]=rev
    tree=gh("repos/"+repo+"/git/trees/"+rev+"?recursive=1")
    if tree.get("truncated"):raise ValueError("truncated_tree")
    repos+=1;emit(ledger,**base,status="TREE",entries=len(tree["tree"]))
    selected=[]
    for x in tree["tree"]:
     if x["type"]!="blob":
      if x["type"]=="commit":emit(ledger,**base,path=x["path"],status="HOLD_SUBMODULE");hold+=1
      continue
     c=classify(x["path"],row["scope"]!="public_default" or repo.split("/")[-1] in PINS or bool(MATH.search(repo)))
     item=dict(base,path=x["path"],blob=x["sha"],bytes=x.get("size",0))
     if c!="candidate" or x.get("size",LIMIT+1)>LIMIT or x.get("mode")=="120000":
      status="NOT_SELECTED" if c=="other" else "HOLD_SIZE_OR_LINK" if c=="candidate" else "HOLD_"+c.upper()
      emit(ledger,**item,status=status);hold+=status.startswith("HOLD");continue
     selected.append((x,item))
    if not selected:continue
    subprocess.run(["git","init","-q","clone"],check=True)
    subprocess.run(["git","-C","clone","-c","core.hooksPath=/dev/null","fetch","--quiet","--depth=1","--filter=blob:limit=4194305","https://github.com/"+repo+".git",rev],check=True,timeout=420)
    for x,item in selected:
     if x["sha"] in seen:emit(ledger,**item,status="DUPLICATE_BLOB");continue
     try:
      b=subprocess.check_output(["git","-C","clone","cat-file","blob",x["sha"]],timeout=30)
      assert hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==x["sha"]
      if SECRET.search(b) or b"\0" in b:raise ValueError("restricted_or_binary")
      b.decode("utf-8")
      frame(out,repo+"@"+rev+"/"+x["path"],b);seen.add(x["sha"]);count+=1;total+=len(b)
      emit(ledger,**item,status="CAPTURED",sha256=hashlib.sha256(b).hexdigest())
     except Exception as e:emit(ledger,**item,status="HOLD_READ",reason=type(e).__name__);hold+=1
   except Exception as e:emit(ledger,**base,status="REPO_HOLD",reason=type(e).__name__);hold+=1
   finally:shutil.rmtree("clone",ignore_errors=True)
   ledger.flush();out.flush()
 print(f"ASOLARIA_CAPTURE|shard={idx}|repos={repos}|files={count}|body_bytes={total}|holds={hold}|json=0")
def hf():
 P("capture").mkdir(exist_ok=True);n=total=hold=repos=0
 def req(url):
  return urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Asolaria-source-capture/1"}),timeout=60)
 with P("capture/coverage.jsonl").open("w") as ledger,P("capture/curriculum.bin").open("wb") as out:
  for author in ("Jessedbrown","DJIDIOMAS"):
   for kind in ("models","datasets","spaces"):
    url="https://huggingface.co/api/"+kind+"?"+urllib.parse.urlencode({"author":author,"limit":100})
    while url:
     try:
      with req(url) as f:rows=json.load(f);link=f.headers.get("Link","")
     except Exception as e:emit(ledger,author=author,kind=kind,status="LIST_HOLD",reason=type(e).__name__);hold+=1;break
     for r in rows:
      if r.get("private"):continue
      rid=r.get("id") or r.get("modelId");repos+=1
      base=dict(platform="huggingface",kind=kind,repo=rid)
      try:
       with req("https://huggingface.co/api/"+kind+"/"+rid) as f:info=json.load(f)
       rev=info["sha"];base["revision"]=rev
       siblings=info.get("siblings",[]);emit(ledger,**base,status="TREE",entries=len(siblings))
       prefix="" if kind=="models" else kind+"/"
       for x in siblings:
        path=x["rfilename"];item=dict(base,path=path);c=classify(path,True)
        if c!="candidate":emit(ledger,**item,status="NOT_SELECTED" if c=="other" else "HOLD_"+c.upper());hold+=c!="other";continue
        try:
         with req("https://huggingface.co/"+prefix+rid+"/resolve/"+rev+"/"+urllib.parse.quote(path,safe="/")) as f:b=f.read(LIMIT+1)
         if len(b)>LIMIT or SECRET.search(b) or b"\0" in b:raise ValueError("size_restricted_or_binary")
         b.decode("utf-8");frame(out,"hf/"+kind+"/"+rid+"@"+rev+"/"+path,b)
         emit(ledger,**item,status="CAPTURED",bytes=len(b),sha256=hashlib.sha256(b).hexdigest());n+=1;total+=len(b)
        except Exception as e:emit(ledger,**item,status="HOLD_READ",reason=type(e).__name__);hold+=1
      except Exception as e:emit(ledger,**base,status="REPO_HOLD",reason=type(e).__name__);hold+=1
     next_page=re.search(r'<([^>]+)>;\s*rel="next"',link);url=next_page[1] if next_page else None
 print(f"ASOLARIA_HUB_CAPTURE|repos={repos}|files={n}|body_bytes={total}|holds={hold}|public_only=1|json=0")
if __name__=="__main__":
 if sys.argv[1]=="roster":roster()
 elif sys.argv[1]=="hf":hf()
 else:shard(int(sys.argv[1]))
