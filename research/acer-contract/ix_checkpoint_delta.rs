// Exact compact predictor checkpoint transform. All byte arithmetic is integer.
// Baseline is the deterministic cold predictor bound to the same catalog.
// This transform does not change the predictor, catalog, or warm stream.
const DELTA_MAGIC:&[u8;8]=b"IXDELTA1";
const DELTA_BLOCK:usize=256;
fn delta_make(base:&[u8],target:&[u8],sparse:bool)->io::Result<Vec<u8>>{
 if base.len()!=target.len()||base.is_empty(){return Err(bad());}
 let mut out=DELTA_MAGIC.to_vec();out.push(u8::from(sparse));
 out.extend((target.len() as u64).to_le_bytes());
 out.extend(sha256(base).0);out.extend(sha256(target).0);
 if sparse{
  let count=base.len().div_ceil(DELTA_BLOCK);
  let bytes=count.div_ceil(8);
  let mut bitmap=vec![0u8;bytes];let mut changes=Vec::new();
  for (i,(a,b)) in base.chunks(DELTA_BLOCK).zip(target.chunks(DELTA_BLOCK)).enumerate(){
   if a!=b{
    bitmap[i/8]|=1<<(i%8);
    changes.extend(a.iter().zip(b).map(|(&x,&y)|x^y));
   }
  }
  out.extend(bitmap);out.extend(changes);
 }else{out.extend(base.iter().zip(target).map(|(&x,&y)|x^y));}
 Ok(out)
}
fn delta_restore(base:&[u8],data:&[u8])->io::Result<Vec<u8>>{
 let mut pos=0usize;
 if switch_take(data,&mut pos,8)?!=DELTA_MAGIC{return Err(bad());}
 let mode=switch_take(data,&mut pos,1)?[0];if mode>1{return Err(bad());}
 let n=usize::try_from(checkpoint_u64(data,&mut pos)?).map_err(|_|bad())?;
 if n!=base.len()||n==0||switch_take(data,&mut pos,32)?!=sha256(base).0{return Err(bad());}
 let expected=switch_take(data,&mut pos,32)?;
 let mut out=base.to_vec();
 if mode==0{
  let d=switch_take(data,&mut pos,n)?;
  for (x,&v) in out.iter_mut().zip(d){*x^=v;}
 }else{
  let count=n.div_ceil(DELTA_BLOCK);let bitmap=switch_take(data,&mut pos,count.div_ceil(8))?;
  if count%8!=0&&bitmap[bitmap.len()-1]>>(count%8)!=0{return Err(bad());}
  for (i,chunk) in out.chunks_mut(DELTA_BLOCK).enumerate(){
   if bitmap[i/8]&(1<<(i%8))!=0{
    let d=switch_take(data,&mut pos,chunk.len())?;
    if d.iter().all(|&x|x==0){return Err(bad());}
    for (x,&v) in chunk.iter_mut().zip(d){*x^=v;}
   }
  }
 }
 if pos!=data.len()||sha256(&out).0!=expected{return Err(bad());}Ok(out)
}
fn delta_cli(mode:&str,glyph:&str,bank_path:&str,source:&str,dest:&str)->io::Result<()>{
 let dict=GlyphDict::load(glyph)?;let bank=IxBank::load(&dict,bank_path)?;
 let binding=real_binding(&dict,&bank);
 let base=checkpoint_freeze(&WidePredictor::new()?,&binding);
 let data=std::fs::read(source)?;
 if data.len()>base.len()+base.len().div_ceil(DELTA_BLOCK).div_ceil(8)+81{return Err(bad());}
 match mode{
  "delta-dense"|"delta-sparse"=>{
   let state=checkpoint_load(&data,&binding)?;
   let out=delta_make(&base,&data,mode=="delta-sparse")?;
   std::fs::write(dest,&out)?;
   println!("DELTA_FREEZE|mode={mode}|state={}|raw={}|delta={}|sha256={}",state.hash(),data.len(),out.len(),sha256(&out).hex());
  },
  "delta-restore"=>{
   let out=delta_restore(&base,&data)?;
   let state=checkpoint_load(&out,&binding)?;
   std::fs::write(dest,&out)?;
   println!("DELTA_RESTORE|state={}|raw={}|sha256={}",state.hash(),out.len(),sha256(&out).hex());
  },
  _=>return Err(bad())
 }
 Ok(())
}
