#!/usr/bin/env python3
"""Generation 2: exact native coding-cost admission, not frequency-only.
Training-only calibration from each of the 19 training Wiki10 partitions
and the deduplicated source training corpus. No held-out source is read here.
Original Rust native codec is unchanged; Python orchestrates integer accounting."""
import json,pathlib,subprocess,sys
from cipc77_universes import seal,digest,BASE
from transfer_learning import sha,measure
from cross_corpus_generations import parse
from variable_external_learning import bank,expand
P=pathlib.Path
N=1000000
def sample(path,out,count):
    p=P(path);size=p.stat().st_size;assert size>=count*N
    d=P(out);d.mkdir()
    with p.open("rb") as f:
        for i in range(count):
            offset=(2*i+1)*size//(2*count)-N//2
            assert 0<=offset<=size-N;f.seek(offset);b=f.read(N);assert len(b)==N
            (d/f"{i:02d}.bin").write_bytes(b)
    seal(d)
    print(f"CALIBRATION|source={digest(p)}|bytes={count*N}|blocks={count}|training_only=1",flush=True)
def train(arm):
    g=(BASE/"glyph.bin").read_bytes();b=(BASE/"inherited.bank").read_bytes()
    levels=parse(g,b);original=parse(g,(P("proposals")/(arm+".bank")).read_bytes())
    assert original[:len(levels)]==levels and len(original)==len(levels)+1
    proposed=original[-1];assert len(proposed)==128
    dirs=[P("calibration")/"cal-source"]+[P("calibration")/f"cal-wiki-{i:02d}" for i in range(19)]
    domains=[]
    for d in dirs:
        subprocess.run(["sha256sum","-c","SHA256SUMS"],cwd=d,check=True)
        paths=sorted(d.glob("*.bin"));assert len(paths)==(19 if d.name=="cal-source" else 1)
        domains.append([p.read_bytes() for p in paths])
    source=domains[0];wiki=[v for d in domains[1:] for v in d]
    assert len(source)==len(wiki)==19 and all(len(x)==N for x in source+wiki)
    raw=source if arm=="asolaria" else wiki if arm=="wiki" else [x for pair in zip(source,wiki) for x in pair]
    # Each block is a separate native exact replay. One global bank cost is paid.
    def score(chosen):
        wire=bank(g,levels+[chosen] if chosen else levels)
        total=len(wire)
        for v in raw:
            cost,_=measure(BASE,wire,v);total+=cost-len(wire)
        return total,wire
    current=[];best,wire=score(current);initial=best;trials=0;accepts=0
    # Equal group budget, immutable ancestor IDs, forward-only training decisions.
    # Each group is proposed by the original full-domain frequency intake.
    for j in range(0,len(proposed),8):
        group=proposed[j:j+8]
        c,new=score(current+group);trials+=1
        if c<best:current+=group;best=c;wire=new;accepts+=1
        print(f"ADMISSION_TRADE|arm={arm}|round={trials}|candidate_cost={c}|retained_cost={best}|accepted={int(c==best and wire==new)}|retained_glyphs={len(current)}",flush=True)
    # A second pass offers rejected groups again as context changes. Never
    # replace ancestry; a rejected group may be useful after another admission.
    for j in range(0,len(proposed),8):
        group=proposed[j:j+8]
        if any(x in current for x in group):continue
        c,new=score(current+group);trials+=1
        ok=c<best
        if ok:current+=group;best=c;wire=new;accepts+=1
        print(f"ADMISSION_TRADE|arm={arm}|round={trials}|candidate_cost={c}|retained_cost={best}|accepted={int(ok)}|retained_glyphs={len(current)}",flush=True)
    assert best<=initial and parse(g,wire)==levels+([current] if current else [])
    d=P("selected");d.mkdir();(d/(arm+".bank")).write_bytes(wire)
    r={"arm":arm,"training_bytes":len(raw)*N,"trials":trials,"accepted_groups":accepts,"retained_glyphs":len(current),"initial_cost":initial,"selected_cost":best,"gain":initial-best,"bank_sha256":sha(wire),"bank_bytes":len(wire),"calibration_scope":"training_only_independent_1MB_frames_not_full_corpus_bpc"}
    (d/"ADMISSION.json").write_text(json.dumps(r,sort_keys=True)+"\n");seal(d)
    print("ADMISSION_FINAL|"+ "|".join(f"{k}={v}" for k,v in r.items()),flush=True)
def collect():
    d=P("banks");d.mkdir()
    (d/"inherited.bank").write_bytes((BASE/"inherited.bank").read_bytes())
    for arm in ["asolaria","wiki","joint"]:
        p=P("selection")/("selected-"+arm)
        subprocess.run(["sha256sum","-c","SHA256SUMS"],cwd=p,check=True)
        r=json.loads((p/"ADMISSION.json").read_text());b=(p/(arm+".bank")).read_bytes()
        assert r["arm"]==arm and r["bank_sha256"]==sha(b) and r["gain"]>=0
        (d/(arm+".bank")).write_bytes(b)
        (d/(arm+".json")).write_text(json.dumps(r,sort_keys=True)+"\n")
    seal(d)
if __name__=="__main__":
    if sys.argv[1]=="sample":sample(sys.argv[2],sys.argv[3],int(sys.argv[4]))
    elif sys.argv[1]=="train":train(sys.argv[2])
    elif sys.argv[1]=="collect":collect()
    else:raise SystemExit("mode")
