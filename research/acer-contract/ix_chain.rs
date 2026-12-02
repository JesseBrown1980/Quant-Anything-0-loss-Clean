// Experimental IX-060 vocabulary/catalog/chain adapter, not live office code.
// Stable 1024 base glyph IDs, two ordered levels of binary chain definitions.
const IX_MAGIC:&[u8;8]=b"ACERIX01";
const IX_ARC:&[u8;8]=b"ASIXPL01";
const IX_CAP:usize=2048;
const IX_LEVEL:usize=512;
struct IxBank{
 levels:[HashMap<(u16,u16),u16>;2],
 exp:Vec<Vec<u8>>,hash:[u8;32]
}
impl IxBank{
 fn load(dict:&GlyphDict,path:&str)->io::Result<Self>{
  let b=std::fs::read(path)?;
  if b.len()<44||&b[..8]!=IX_MAGIC||b[8..40]!=dict.hash{return Err(bad());}
  let n1=u16::from_le_bytes(b[40..42].try_into().unwrap()) as usize;
  let n2=u16::from_le_bytes(b[42..44].try_into().unwrap()) as usize;
  if n1>IX_LEVEL||n2>IX_LEVEL||b.len()!=44+4*(n1+n2){return Err(bad());}
  let mut exp=dict.exp.clone();let mut levels=[HashMap::new(),HashMap::new()];
  let mut pos=44;
  for (level,n) in [n1,n2].into_iter().enumerate(){
   let bound=exp.len();
   for _ in 0..n{
    let a=u16::from_le_bytes(b[pos..pos+2].try_into().unwrap());
    let z=u16::from_le_bytes(b[pos+2..pos+4].try_into().unwrap());pos+=4;
    if usize::from(a)>=bound||usize::from(z)>=bound{return Err(bad());}
    let id=exp.len();
    if id>=IX_CAP||levels[level].insert((a,z),id as u16).is_some(){return Err(bad());}
    let mut v=exp[usize::from(a)].clone();v.extend_from_slice(&exp[usize::from(z)]);
    if v.len()>160{return Err(bad());}
    exp.push(v);
   }
  }
  Ok(Self{levels,exp,hash:sha256(&b).0})
 }
 fn replace(tokens:&[u16],pairs:&HashMap<(u16,u16),u16>)->Vec<u16>{
  if pairs.is_empty(){return tokens.to_vec();}
  let mut out=Vec::with_capacity(tokens.len());let mut i=0;
  while i<tokens.len(){
   if i+1<tokens.len(){if let Some(&id)=pairs.get(&(tokens[i],tokens[i+1])){out.push(id);i+=2;continue;}}
   out.push(tokens[i]);i+=1;
  }
  out
 }
 fn tokenize(&self,dict:&mut GlyphDict,b:&[u8])->Vec<u16>{
  let a=dict.tokenize(b);let x=Self::replace(&a,&self.levels[0]);Self::replace(&x,&self.levels[1])
 }
}
fn ix_choose(counts:HashMap<(u16,u16),u64>,bound:usize,level:usize)->Vec<(u16,u16)>{
 let mut rows=counts.into_iter().filter(|&(p,n)|{
  n>=8&&(level==0||usize::from(p.0)>=1024||usize::from(p.1)>=1024)
 }).collect::<Vec<_>>();
 // Stable count order, then canonical pair identity. No holdout consultation.
 rows.sort_unstable_by_key(|&(p,n)|(Reverse(n),p));rows.truncate(IX_LEVEL);
 assert!(rows.iter().all(|&(p,_)|usize::from(p.0)<bound&&usize::from(p.1)<bound));
 rows.into_iter().map(|(p,_)|p).collect()
}
fn ix_train(dict:&mut GlyphDict,seed:&[u8],path:&str,control:&str)->io::Result<()>{
 if seed.len()!=10_000_000{return Err(bad());}
 let frames=seed.chunks(W).map(|b|dict.tokenize(b)).collect::<Vec<_>>();
 let mut counts=HashMap::new();
 for f in &frames{for p in f.windows(2){*counts.entry((p[0],p[1])).or_insert(0u64)+=1;}}
 let l1=ix_choose(counts,1024,0);assert_eq!(l1.len(),IX_LEVEL);
 let m1=l1.iter().enumerate().map(|(i,&p)|(p,(1024+i) as u16)).collect::<HashMap<_,_>>();
 let mut counts=HashMap::new();let mut a_count=0u64;let mut b_count=0u64;
 for f in &frames{
  a_count+=f.len() as u64;
  let x=IxBank::replace(f,&m1);b_count+=x.len() as u64;
  for p in x.windows(2){*counts.entry((p[0],p[1])).or_insert(0u64)+=1;}
 }
 let l2=ix_choose(counts,1024+l1.len(),1);assert_eq!(l2.len(),IX_LEVEL);
 let mut b=Vec::new();b.extend(IX_MAGIC);b.extend(dict.hash);
 b.extend((l1.len() as u16).to_le_bytes());b.extend((l2.len() as u16).to_le_bytes());
 for &(x,y) in l1.iter().chain(&l2){b.extend(x.to_le_bytes());b.extend(y.to_le_bytes());}
 std::fs::write(path,&b)?;
 let mut empty=b[..40].to_vec();empty.extend([0u8;4]);std::fs::write(control,&empty)?;
 let bank=IxBank::load(dict,path)?;let mut final_count=0u64;
 for frame in seed.chunks(W){
  let ids=bank.tokenize(dict,frame);final_count+=ids.len() as u64;
  let mut bytes=Vec::new();for id in ids{bytes.extend_from_slice(&bank.exp[usize::from(id)]);}
  assert_eq!(bytes,frame);
 }
 println!("IX_BANK|source_bytes={}|source_sha256={}|level1={}|level2={}|base_glyphs=1024|catalog_ids={}|bank_bytes={}|bank_sha256={}|base_tokens={a_count}|level1_tokens={b_count}|level2_tokens={final_count}|train_inverse=EXACT|decoder_seed_bytes=0|scope=EXPERIMENTAL_IX_ADAPTER",seed.len(),sha256(seed).hex(),l1.len(),l2.len(),bank.exp.len(),b.len(),sha256(&b).hex());
 Ok(())
}
fn ix_run(enc:bool,mut dict:GlyphDict,bank:IxBank)->io::Result<()>{
 let mut header=[0u8;72];header[..8].copy_from_slice(IX_ARC);header[8..40].copy_from_slice(&dict.hash);header[40..].copy_from_slice(&bank.hash);
 let mut state=IxLearner::new(11,Prior::load(2048,None)?,false);
 let mut input=io::stdin().lock();let mut out=io::stdout().lock();
 let(mut raw,mut frames,mut archive)=(0u64,0u64,72u64);
 if enc{
  out.write_all(&header)?;let mut b=vec![0;W];
  loop{
   let n=read_block(&mut input,&mut b)?;if n==0{break;}
   let tokens=bank.tokenize(&mut dict,&b[..n]);let mut e=OnlineEnc::new();
   for &x in &tokens{state.put(usize::from(x),&mut e);}
   let payload=e.finish();
   out.write_all(&(n as u32).to_le_bytes())?;out.write_all(&(tokens.len() as u32).to_le_bytes())?;
   out.write_all(&(payload.len() as u32).to_le_bytes())?;out.write_all(&sha256(&b[..n]).0)?;out.write_all(&payload)?;
   raw+=n as u64;frames+=1;archive+=44+payload.len() as u64;
  }
 }else{
  let mut h=[0;72];input.read_exact(&mut h)?;if h!=header{return Err(bad());}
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
    if x>=bank.exp.len()||b.len()+bank.exp[x].len()>n{return Err(bad());}
    b.extend_from_slice(&bank.exp[x]);
   }
   if b.len()!=n||sha256(&b).0!=h[12..44]{return Err(bad());}
   out.write_all(&b)?;raw+=n as u64;frames+=1;archive+=44+size as u64;
  }
 }
 out.flush()?;
 eprintln!("IX_PLAY|phase={}|raw_bytes={raw}|frames={frames}|archive_bytes={archive}|symbols={}|state_sha256={}|dict_sha256={}|bank_sha256={}|catalog_ids={}|updates_stored=0|decoder_seed_bytes=0",if enc{"encode"}else{"decode"},state.symbols,state.hash(),sha256(&std::fs::read(std::env::args().nth(2).unwrap())?).hex(),sha256(&std::fs::read(std::env::args().nth(3).unwrap())?).hex(),bank.exp.len());
 Ok(())
}
fn main()->io::Result<()>{
 let a=std::env::args().collect::<Vec<_>>();
 if a.len()<3{return Err(bad());}
 let mut dict=GlyphDict::load(&a[2])?;
 match a[1].as_str(){
  "train" if a.len()==6=>ix_train(&mut dict,&std::fs::read(&a[3])?,&a[4],&a[5]),
  "encode"|"decode" if a.len()==4=>{let bank=IxBank::load(&dict,&a[3])?;ix_run(a[1]=="encode",dict,bank)},
  _=>Err(bad())
 }
}
