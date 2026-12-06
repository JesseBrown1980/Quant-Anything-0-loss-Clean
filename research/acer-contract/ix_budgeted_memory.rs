// Experimental selective memory retention. This deliberately creates a new
// predictor state, rather than claiming exact restoration of the full state.
// Lossless reconstruction of the payload remains mandatory.
fn retain_cli(mode:&str,glyph:&str,bank_path:&str,source:&str,dest:&str)->io::Result<()>{
 let dict=GlyphDict::load(glyph)?;let bank=IxBank::load(&dict,bank_path)?;
 let binding=real_binding(&dict,&bank);
 let old=checkpoint_load(&std::fs::read(source)?,&binding)?;
 let mut s=WidePredictor::new()?;let mut retained=0usize;
 match mode{
  "retain-base"=>{
   for (p,q) in s.pages.iter_mut().zip(&old.pages){
    retained+=p.base.p.iter().zip(&q.base.p).filter(|(a,b)|a!=b).count();
    p.base.p.clone_from(&q.base.p);p.base.w.clone_from(&q.base.w);
   }
  },
  "retain-hot8"|"retain-hot32"|"retain-hot128"=>{
   let cutoff=match mode{"retain-hot8"=>8,"retain-hot32"=>32,_=>128};
   for (p,q) in s.pages.iter_mut().zip(&old.pages){
    for (a,b) in p.cells.iter_mut().zip(&q.cells){
     if b.tag!=u64::MAX&&b.visits>=cutoff{*a=*b;retained+=1;}
    }
   }
  },
  _=>return Err(bad())
 }
 let b=checkpoint_freeze(&s,&binding);
 if checkpoint_load(&b,&binding)?.hash()!=s.hash(){return Err(bad());}
 std::fs::write(dest,&b)?;
 println!("RETAIN_STATE|mode={mode}|entries={retained}|parent={}|state={}|sha256={}",old.hash(),s.hash(),sha256(&b).hex());
 Ok(())
}
