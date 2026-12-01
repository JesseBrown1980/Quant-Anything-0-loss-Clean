// New repeated-exposure experiment. No source-private weights or hidden
// state are assumed by the decoder. The exact seed must accompany playback.
// Appended to the accepted context learner and glyph codec.
const EMAGIC:&[u8;8]=b"ASEXPO01";
fn seed_train(state:&mut Learner2,dict:&mut GlyphDict,seed:&[u8],rounds:u8){
 for _ in 0..rounds{
  state.prev2=0;state.base.prev=0;
  for frame in seed.chunks(W){
   let tokens=dict.tokenize(frame);let mut sink=OnlineEnc::new();
   for x in tokens{state.put(usize::from(x),&mut sink);}
   // Replaying observations rather than storing their arithmetic stream.
   let _=sink.finish();
  }
 }
 state.prev2=0;state.base.prev=0;
}
fn exposure_run(enc:bool,mut dict:GlyphDict,prior:Prior,neural:bool,seed:&[u8],rounds:u8)->io::Result<()>{
 if ![0,1,3,9,27,81].contains(&rounds)||rounds==0&&!seed.is_empty()||rounds!=0&&seed.is_empty(){return Err(bad());}
 let mut header=[0u8;106];header[..8].copy_from_slice(EMAGIC);
 header[8]=rounds;header[9]=u8::from(neural);
 header[10..42].copy_from_slice(&sha256(seed).0);
 header[42..74].copy_from_slice(&dict.hash);header[74..106].copy_from_slice(&prior.hash);
 let mut state=Learner2::new(10,prior,neural);
 seed_train(&mut state,&mut dict,seed,rounds);
 let initial=state.hash();let seed_symbols=state.symbols;
 let mut input=io::stdin().lock();let mut out=io::stdout().lock();
 let(mut raw,mut frames,mut archive)=(0u64,0u64,106u64);
 if enc{
  out.write_all(&header)?;let mut b=vec![0;W];
  loop{
   let n=read_block(&mut input,&mut b)?;if n==0{break;}
   let tokens=dict.tokenize(&b[..n]);let mut e=OnlineEnc::new();
   for &x in &tokens{state.put(usize::from(x),&mut e);}
   let payload=e.finish();
   out.write_all(&(n as u32).to_le_bytes())?;out.write_all(&(tokens.len() as u32).to_le_bytes())?;
   out.write_all(&(payload.len() as u32).to_le_bytes())?;out.write_all(&sha256(&b[..n]).0)?;out.write_all(&payload)?;
   raw+=n as u64;frames+=1;archive+=44+payload.len() as u64;
  }
 }else{
  let mut h=[0;106];input.read_exact(&mut h)?;if h!=header{return Err(bad());}
  loop{
   let mut h=[0u8;44];let got=read_block(&mut input,&mut h)?;if got==0{break;}if got!=44{return Err(bad());}
   let n=u32::from_le_bytes(h[..4].try_into().unwrap()) as usize;
   let count=u32::from_le_bytes(h[4..8].try_into().unwrap()) as usize;
   let size=u32::from_le_bytes(h[8..12].try_into().unwrap()) as usize;
   if n==0||n>W||count==0||count>n||size<4||size>12*n+16{return Err(bad());}
   let mut payload=vec![0;size];input.read_exact(&mut payload)?;let mut d=OnlineDec::new(&payload);
   let mut b=Vec::with_capacity(n);
   for _ in 0..count{
    let x=state.get(&mut d);
    if b.len()+dict.exp[x].len()>n{return Err(bad());}b.extend_from_slice(&dict.exp[x]);
   }
   if b.len()!=n||sha256(&b).0!=h[12..44]{return Err(bad());}
   out.write_all(&b)?;raw+=n as u64;frames+=1;archive+=44+size as u64;
  }
 }
 out.flush()?;
 eprintln!("EXPOSURE|phase={}|rounds={rounds}|neural={}|seed_bytes={}|seed_symbols={seed_symbols}|seed_sha256={}|initial_state_sha256={initial}|final_state_sha256={}|target_symbols={}|raw_bytes={raw}|frames={frames}|archive_bytes={archive}|updates_stored=0",
  if enc{"encode"}else{"decode"},u8::from(neural),seed.len(),sha256(seed).hex(),state.hash(),state.symbols-seed_symbols);
 Ok(())
}
fn main()->io::Result<()>{
 let a=std::env::args().collect::<Vec<_>>();if a.len()!=6{return Err(bad());}
 let enc=match a[1].as_str(){"encode"=>true,"decode"=>false,_=>return Err(bad())};
 let dict=GlyphDict::load(&a[2])?;
 let neural=a[3]!="cold";let prior=Prior::load(1024,if neural{Some(&a[3])}else{None})?;
 let rounds:u8=a[4].parse().map_err(|_|bad())?;
 let seed=if rounds==0{Vec::new()}else{std::fs::read(&a[5])?};
 exposure_run(enc,dict,prior,neural,&seed,rounds)
}
