// Appended to source-pinned sync_online.rs with its main renamed.
// Native learned glyph representation; no change to original glyph IDs.
use std::collections::{HashMap,BinaryHeap};
use std::cmp::Reverse;
const GMAGIC:&[u8;8]=b"ASGLYP01";
struct GlyphDict{
 exp:Vec<Vec<u8>>,
 pairs:HashMap<(u16,u16),u16>,
 hash:[u8;32],
 cache:HashMap<Vec<u8>,Vec<u16>>
}
impl GlyphDict{
 fn load(path:&str)->io::Result<Self>{
  let b=std::fs::read(path)?;
  if b.len()!=8+768*4||&b[..8]!=b"ACERGM01"{return Err(bad());}
  let mut exp=(0..256).map(|i|vec![i as u8]).collect::<Vec<_>>();
  let mut pairs=HashMap::new();
  for c in b[8..].chunks_exact(4){
   let a=u16::from_le_bytes(c[..2].try_into().unwrap());
   let z=u16::from_le_bytes(c[2..].try_into().unwrap());
   let id=exp.len();
   if usize::from(a)>=id||usize::from(z)>=id||pairs.insert((a,z),id as u16).is_some(){return Err(bad());}
   let mut e=exp[usize::from(a)].clone();e.extend_from_slice(&exp[usize::from(z)]);
   if e.len()>W{return Err(bad());}
   exp.push(e);
  }
  Ok(Self{exp,pairs,hash:sha256(&b).0,cache:HashMap::new()})
 }
 fn word(&self,w:&[u8])->Vec<u16>{
  let n=w.len();if n<2{return w.iter().map(|&x|u16::from(x)).collect();}
  let mut sym=w.iter().map(|&x|u16::from(x)).collect::<Vec<_>>();
  let mut next=(1..=n).collect::<Vec<_>>();
  let mut prev=(0..n).map(|i|if i==0{n}else{i-1}).collect::<Vec<_>>();
  let mut alive=vec![true;n];
  let mut heap=BinaryHeap::<Reverse<(u16,usize)>>::new();
  let push=|i:usize,s:&[u16],next:&[usize],h:&mut BinaryHeap<Reverse<(u16,usize)>>|{
   if i<n&&next[i]<n{
    if let Some(&id)=self.pairs.get(&(s[i],s[next[i]])){h.push(Reverse((id,i)));}
   }
  };
  for i in 0..n-1{push(i,&sym,&next,&mut heap);}
  while let Some(Reverse((id,i)))=heap.pop(){
   if !alive[i]||next[i]>=n{continue;}
   let j=next[i];
   if self.pairs.get(&(sym[i],sym[j]))!=Some(&id){continue;}
   sym[i]=id;alive[j]=false;next[i]=next[j];
   if next[i]<n{prev[next[i]]=i;}
   push(prev[i],&sym,&next,&mut heap);push(i,&sym,&next,&mut heap);
  }
  sym.into_iter().zip(alive).filter_map(|(x,a)|if a{Some(x)}else{None}).collect()
 }
 fn tokenize(&mut self,b:&[u8])->Vec<u16>{
  fn ws(x:u8)->bool{matches!(x,b' '|b'\t'|b'\n'|b'\r'|11|12)}
  let mut out=Vec::with_capacity(b.len());let mut i=0;
  while i<b.len(){
   let kind=ws(b[i]);let mut j=i+1;
   while j<b.len()&&ws(b[j])==kind{j+=1;}
   let w=&b[i..j];
   if w.len()<=256{
    if let Some(t)=self.cache.get(w){out.extend_from_slice(t);}
    else{
     let t=self.word(w);out.extend_from_slice(&t);
     if self.cache.len()>=65536{self.cache.clear();}
     self.cache.insert(w.to_vec(),t);
    }
   }else{out.extend(self.word(w));}
   i=j;
  }
  out
 }
}
fn glyph_run(enc:bool,mut dict:GlyphDict,prior:Prior,neural:bool)->io::Result<()>{
 let mut input=io::stdin().lock();let mut out=io::stdout().lock();
 let mut header=[0u8;74];header[..8].copy_from_slice(GMAGIC);header[8]=10;header[9]=u8::from(neural);
 header[10..42].copy_from_slice(&prior.hash);header[42..].copy_from_slice(&dict.hash);
 let mut state=Learner::new(10,prior,neural);
 let(mut raw,mut frames,mut archive)=(0u64,0u64,74u64);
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
  let mut h=[0;74];input.read_exact(&mut h)?;if h!=header{return Err(bad());}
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
    if b.len()+dict.exp[x].len()>n{return Err(bad());}
    b.extend_from_slice(&dict.exp[x]);
   }
   if b.len()!=n||sha256(&b).0!=h[12..44]{return Err(bad());}
   out.write_all(&b)?;raw+=n as u64;frames+=1;archive+=44+size as u64;
  }
 }
 out.flush()?;
 eprintln!("LEARNED_GLYPH|phase={}|neural={}|raw_bytes={raw}|frames={frames}|archive_bytes={archive}|symbols={}|state_sha256={}|dict_sha256={}|updates_stored=0",if enc{"encode"}else{"decode"},u8::from(neural),state.symbols,state.hash(),sha256(&std::fs::read(std::env::args().nth(2).unwrap())?).hex());
 Ok(())
}
fn main()->io::Result<()>{
 let a=std::env::args().collect::<Vec<_>>();
 if a.len()<3{return Err(bad());}
 let mut dict=GlyphDict::load(&a[2])?;
 if a[1]=="tokenize"&&a.len()==3{
  let mut b=Vec::new();io::stdin().read_to_end(&mut b)?;
  let mut out=io::stdout().lock();
  for x in dict.tokenize(&b){out.write_all(&x.to_le_bytes())?;}
  return out.flush();
 }
 if a.len()!=4{return Err(bad());}
 let enc=match a[1].as_str(){"encode"=>true,"decode"=>false,_=>return Err(bad())};
 let neural=a[3]!="cold";let prior=Prior::load(1024,if neural{Some(&a[3])}else{None})?;
 glyph_run(enc,dict,prior,neural)
}
