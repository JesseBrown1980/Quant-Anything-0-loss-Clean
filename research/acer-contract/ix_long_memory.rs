// Long-stream warm/cold test: one state initialization per stream.
// Existing IXWARM01 frames are carried unchanged within length-delimited
// blocks. Both arms use the same block boundaries and continuous adaptation.
const LONG_BLOCK:usize=8_000_000;
const LONG_TOTAL:usize=128_000_000;
fn long_cli(mode:&str,glyph:&str,bank_path:&str,state_path:&str)->io::Result<()>{
 let mut dict=GlyphDict::load(glyph)?;
 let bank=IxBank::load(&dict,bank_path)?;
 let binding=real_binding(&dict,&bank);
 let mut state=if state_path=="cold"{WidePredictor::new()?}else{
  checkpoint_load(&std::fs::read(state_path)?,&binding)?
 };
 let before=state.hash();
 let mut input=io::stdin().lock();let mut output=io::stdout().lock();
 let mut total=0usize;let mut blocks=0usize;let mut payload=0usize;
 if mode=="long-encode"{
  output.write_all(b"IXLONG01")?;
  let mut b=vec![0u8;LONG_BLOCK];
  loop{
   let n=read_block(&mut input,&mut b)?;
   if n==0{break;}
   total=total.checked_add(n).ok_or_else(bad)?;
   if total>LONG_TOTAL{return Err(bad());}
   let arc=real_encode(&mut state,&mut dict,&bank,&b[..n],&binding)?;
   output.write_all(&(arc.len() as u32).to_le_bytes())?;
   output.write_all(&arc)?;
   blocks+=1;payload+=arc.len();
  }
  output.write_all(&0u32.to_le_bytes())?;
 }else if mode=="long-decode"{
  let mut magic=[0u8;8];input.read_exact(&mut magic)?;
  if &magic!=b"IXLONG01"{return Err(bad());}
  let mut previous_short=false;
  loop{
   let mut h=[0u8;4];input.read_exact(&mut h)?;
   let n=u32::from_le_bytes(h) as usize;
   if n==0{break;}
   if previous_short||n>12*LONG_BLOCK+100_000{return Err(bad());}
   let mut arc=vec![0u8;n];input.read_exact(&mut arc)?;
   let raw=real_decode(&mut state,&bank,&arc,&binding)?;
   if raw.len()>LONG_BLOCK{return Err(bad());}
   total=total.checked_add(raw.len()).ok_or_else(bad)?;
   if total>LONG_TOTAL{return Err(bad());}
   previous_short=raw.len()!=LONG_BLOCK;
   output.write_all(&raw)?;blocks+=1;payload+=n;
  }
  let mut tail=[0u8;1];if input.read(&mut tail)?!=0{return Err(bad());}
 }else{return Err(bad());}
 if total==0||blocks==0{return Err(bad());}
 output.flush()?;
 eprintln!("LONG_STATE|before={before}|after={}|raw_bytes={total}|blocks={blocks}|payload_bytes={payload}|initializations=1",state.hash());
 Ok(())
}
