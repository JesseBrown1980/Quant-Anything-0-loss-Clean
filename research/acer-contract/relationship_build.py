#!/usr/bin/env python3
"""Generate a source-pinned player with sparse relationship initialization only."""
from pathlib import Path
s=Path("research/acer-contract/learned_glyph_sync.rs").read_text().split("\nfn main()->io::Result<()>{",1)[0]
def edit(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
edit('b"ASGLYP01"','b"ASGLYP03"')
edit('fn glyph_run(enc:bool,mut dict:GlyphDict,prior:Prior,neural:bool)->io::Result<()>','fn glyph_run(enc:bool,mut dict:GlyphDict,bank:&str)->io::Result<()>')
edit('let mut header=[0u8;74];header[..8].copy_from_slice(GMAGIC);header[8]=10;header[9]=u8::from(neural);','let mut header=[0u8;106];header[..8].copy_from_slice(GMAGIC);header[8]=10;header[9]=0;')
edit('header[10..42].copy_from_slice(&prior.hash);header[42..].copy_from_slice(&dict.hash);','let (mut state,bank_hash)=rel_load(bank,dict.hash)?;\n header[42..74].copy_from_slice(&dict.hash);header[74..106].copy_from_slice(&bank_hash);')
edit('let mut state=Learner::new(10,prior,neural);','let initial=state.hash();')
edit('(0u64,0u64,74u64)','(0u64,0u64,106u64)')
edit('let mut h=[0;74];','let mut h=[0;106];')
edit('LEARNED_GLYPH|phase={}|neural={}','REL_PLAY|phase={}|neural=0')
edit('u8::from(neural),state.symbols','state.symbols')
edit('|updates_stored=0",if enc','|updates_stored=0|initial_state_sha256={initial}|bank_sha256={}|decoder_seed_bytes=0",if enc')
edit('std::env::args().nth(2).unwrap())?).hex());','std::env::args().nth(2).unwrap())?).hex(),sha256(&std::fs::read(bank)?).hex());')
s+='''
fn main()->io::Result<()>{
 let a=std::env::args().collect::<Vec<_>>();
 if a.len()<3{return Err(bad());}
 let mut dict=GlyphDict::load(&a[2])?;
 match a[1].as_str(){
  "train" if a.len()==5=>rel_train(&mut dict,&std::fs::read(&a[3])?,&a[4]),
  "encode"|"decode" if a.len()==4=>glyph_run(a[1]=="encode",dict,&a[3]),
  _=>Err(bad())
 }
}
'''
Path("work/relationship.rs").open("a").write(s)
