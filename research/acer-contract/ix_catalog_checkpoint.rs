// Admit an append-only descendant without changing the meaning of any
// predictor address. A removed/reordered/redefined symbol is not migratable.
fn catalog_descendant(parent:&IxBank,child:&IxBank)->io::Result<()>{
 if child.exp.len()<=parent.exp.len()||!child.exp.starts_with(&parent.exp)||
 child.levels.len()<=parent.levels.len()||!child.levels.starts_with(&parent.levels){return Err(bad());}
 Ok(())
}
fn catalog_cli(mode:&str,glyph:&str,parent_path:&str,child_path:&str,source:&str,dest:&str)->io::Result<()>{
 let mut dict=GlyphDict::load(glyph)?;
 let parent=IxBank::load(&dict,parent_path)?;
 let child=IxBank::load(&dict,child_path)?;
 catalog_descendant(&parent,&child)?;
 let before_binding=real_binding(&dict,&parent);
 let after_binding=real_binding(&dict,&child);
 match mode{
  "catalog-migrate"=>{
   let s=checkpoint_load(&std::fs::read(source)?,&before_binding)?;
   let before=s.hash();
   let b=checkpoint_freeze(&s,&after_binding);
   let back=checkpoint_load(&b,&after_binding)?;
   if back.hash()!=before{return Err(bad());}
   std::fs::write(dest,&b)?;
   println!("CATALOG_MIGRATE|old_ids={}|new_ids={}|state={before}|old_binding={}|new_binding={}|checkpoint_sha256={}",parent.exp.len(),child.exp.len(),sha256(&before_binding).hex(),sha256(&after_binding).hex(),sha256(&b).hex());
  },
  "catalog-reference"=>{
   let train=std::fs::read(source)?;
   if train.is_empty()||train.len()>16_000_000{return Err(bad());}
   let raw=real_read()?;let mut s=WidePredictor::new()?;
   real_warm(&mut s,&mut dict,&parent,&train);
   let before=s.hash();
   let out=real_encode(&mut s,&mut dict,&child,&raw,&after_binding)?;
   io::stdout().write_all(&out)?;
   eprintln!("REAL_STATE|before={before}|after={}",s.hash());
  },
  _=>return Err(bad())
 }
 Ok(())
}
