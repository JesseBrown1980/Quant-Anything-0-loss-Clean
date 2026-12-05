#!/usr/bin/env python3
"""Construct experimental warm live learner and standalone playback binaries.
Prior formats stay unchanged. Only prefix-preserving, single-lineage banks.
"""
from pathlib import Path as P
def change(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b,1)
root=P("research/acer-contract")
extra="\n".join((root/x).read_text() for x in ("ix_predictor_checkpoint.rs","ix_real_predictor_resume.rs","ix_catalog_checkpoint.rs","ix_checkpoint_delta.rs"))
extra+="""
fn warm_initial(dict:&GlyphDict,first:&str)->io::Result<WidePredictor>{
 if let Some(path)=std::env::var_os("WARM_INITIAL_STATE"){
  let b=IxBank::load(dict,first)?;
  checkpoint_load(&std::fs::read(path)?,&real_binding(dict,&b))
 }else{WidePredictor::new()}
}
fn warm_finish(s:&WidePredictor,dict:&GlyphDict,lib:&WideLibrary)->io::Result<()>{
 let bank=lib.banks.last().ok_or_else(bad)?;
 if lib.exp!=bank.exp{return Err(bad());}
 if let Some(path)=std::env::var_os("WARM_FINAL_STATE"){
  std::fs::write(path,checkpoint_freeze(s,&real_binding(dict,bank)))?;
 }
 Ok(())
}
"""
for name,source in (("warm-live","ix-wide-live"),("warm-play","ix-wide-pack")):
    s=P("work",source+".rs").read_text()
    s=change(s,"IXPG4096","IXPW0001")
    if name=="warm-live":
        a,b=s.split("fn live_run(",1)
        b=change(b,"let mut state=WidePredictor::new()?;let mut journal=WideJournal::new(&state);","if !prefix_catalogs.is_empty(){return Err(bad());} let mut state=warm_initial(&dict,initial)?;let mut journal=WideJournal::new(&state);") if "prefix_catalogs" in b else b
        # The prefix vector has been moved into catalogs by this point.
        b=b.replace("if !prefix_catalogs.is_empty(){return Err(bad());}","if lib.banks.len()!=1{return Err(bad());}")
        assert "let mut state=warm_initial(&dict,initial)?" in b
        b=change(b,' println!("LIVE_FINAL|',' warm_finish(&state,&dict,&lib)?;\n println!("LIVE_FINAL|')
        s=a+"fn live_run("+b
    else:
        # The generated translation unit contains legacy append/stream
        # decoders with the same archive-length statement. Scope the edit.
        a,b=s.split("fn wide_run(",1)
        b=change(b,"let mut state=WidePredictor::new()?;let mut visible=0usize;let mut inits=1usize;","let mut state=warm_initial(&dict,&paths[0])?;let mut visible=0usize;let mut inits=1usize;")
        b=change(b," let archive=if enc{output.len()}else{input.len()};"," warm_finish(&state,&dict,&lib)?;\n let archive=if enc{output.len()}else{input.len()};")
        s=a+"fn wide_run("+b
    s=change(s,"fn ix_run(enc:bool,",extra+"\nfn ix_run(enc:bool,")
    dispatch=" let mut dict=GlyphDict::load(&a[2])?;"
    s=change(s,dispatch,' if a.len()==6&&a[1].starts_with("delta-"){return delta_cli(&a[1],&a[2],&a[3],&a[4],&a[5]);}\n if a.len()==7&&a[1].starts_with("catalog-"){return catalog_cli(&a[1],&a[2],&a[3],&a[4],&a[5],&a[6]);}\n if a.len()==5&&a[1].starts_with("real-"){return real_cli(&a[1],&a[2],&a[3],&a[4]);}\n if a.len()==3&&a[1].starts_with("checkpoint-"){return checkpoint_cli(&a[1],&a[2]);}\n'+dispatch)
    P("work","ix-"+name+".rs").write_text(s)
