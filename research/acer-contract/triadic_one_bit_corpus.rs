// Jesse Daniel Brown Triadic One-Bit Loop — source-bound application.
// Reference: JesseBrown1980/Jesse-Daniel-Brown-Triadic-One-Bit-Loop
// README blob bf618bccd442ec007337ea03d81be41cc6757616.
// Full-byte experiment: x=3*q+s, 0<=x<=255, s in Z3.
// All stays, direction decisions, quotient bits, framing and decoder are paid.
// Compare same prior-byte contexts, same adaptation and same quotient tree.
// No claim that arbitrary bytes or trits cost one bit.
const TRIAD_MAGIC:&[u8;8]=b"TRIAD001";
fn triad_step(s:u8,b:u8)->u8{assert!(s<3&&b<2);(s+if b==1{1}else{2})%3}
fn triad_direction(s:u8,t:u8)->Option<u8>{assert!(s<3&&t<3);match (t+3-s)%3{0=>None,1=>Some(1),2=>Some(0),_=>unreachable!()}}
fn triad_check(){
 let mut paths=0u64;
 for initial in 0..3u8{for n in 0..=12{for mask in 0..(1u32<<n){
  let mut s=initial;let mut recovered=0u32;
  for j in 0..n{let b=((mask>>j)&1) as u8;let t=triad_step(s,b);
   assert_eq!(triad_step(t,1-b),s);assert_eq!(triad_direction(s,t),Some(b));
   recovered|=u32::from(triad_direction(s,t).unwrap())<<j;s=t;
  }
  assert_eq!(mask,recovered);paths+=1;
 }}}
 assert_eq!(paths,24573);
 // Synchronized 60D orbit: shared direction v, only three reachable points.
 let start=std::array::from_fn::<_,60,_>(|j|(j%3) as u8);
 let v=std::array::from_fn::<_,60,_>(|j|((j/3)%3) as u8);
 let mut s=start;
 for _ in 0..3{for j in 0..60{s[j]=(s[j]+v[j])%3;}}
 assert_eq!(s,start);
 println!("TRIADIC_KERNEL|status=PASS|paths={paths}|dimensions=60|direction_inverse=1|stay_explicit=1|json=0");
}
struct TriadModel{
 // Two first-stage trees per previous byte. In relative mode, first
 // decision is STAY; otherwise first decision is absolute state zero.
 phase:[[u16;2];256],
 quotient:Vec<u16>,
 previous:u8,
 counts:[u64;3], // stay, forward, reverse
 relative:bool,
}
impl TriadModel{
 fn new(relative:bool)->Self{Self{phase:[[2048;2];256],quotient:vec![2048;256*3*128],previous:0,counts:[0;3],relative}}
 fn adapt(p:&mut u16,b:u8){let x=i32::from(*p);let err=i32::from(b)*4096-x;let d=err/32;*p=(x+if d==0{err.signum()}else{d}).clamp(1,4095) as u16;}
 fn put(p:&mut u16,b:u8,e:&mut OnlineEnc){e.bit(*p,b);Self::adapt(p,b);}
 fn get(p:&mut u16,d:&mut OnlineDec<'_>)->u8{let b=d.bit(*p);Self::adapt(p,b);b}
 fn qindex(&self,s:u8,node:usize)->usize{(usize::from(self.previous)*3+usize::from(s))*128+node}
 fn record(&mut self,s:u8,x:u8){let k=match triad_direction(self.previous%3,s){None=>0,Some(1)=>1,Some(0)=>2,_=>unreachable!()};self.counts[k]+=1;self.previous=x;}
 fn encode(&mut self,x:u8,e:&mut OnlineEnc){
  let s=x%3;let prev=self.previous%3;let p=&mut self.phase[usize::from(self.previous)];
  let stop=if self.relative{s==prev}else{s==0};
  Self::put(&mut p[0],u8::from(stop),e);
  if !stop{let bit=if self.relative{triad_direction(prev,s).unwrap()}else{s-1};Self::put(&mut p[1],bit,e);}
  let q=x/3;let mut node=1;
  for j in (0..7).rev(){let b=(q>>j)&1;let i=self.qindex(s,node);Self::put(&mut self.quotient[i],b,e);node=node*2+usize::from(b);}
  self.record(s,x);
 }
 fn decode(&mut self,d:&mut OnlineDec<'_>)->u8{
  let prev=self.previous%3;let p=&mut self.phase[usize::from(self.previous)];
  let stop=Self::get(&mut p[0],d)==1;
  let s=if stop{if self.relative{prev}else{0}}else{let b=Self::get(&mut p[1],d);if self.relative{triad_step(prev,b)}else{1+b}};
  let mut node=1;
  for _ in 0..7{let i=self.qindex(s,node);let b=Self::get(&mut self.quotient[i],d);node=node*2+usize::from(b);}
  let x=3*(node-128)+usize::from(s);assert!(x<=255);let x=x as u8;self.record(s,x);x
 }
 fn hash(&self)->String{
  let mut b=vec![self.previous,u8::from(self.relative)];
  for row in &self.phase{for p in row{b.extend(p.to_le_bytes());}}
  for p in &self.quotient{b.extend(p.to_le_bytes());}
  for x in self.counts{b.extend(x.to_le_bytes());}
  sha256(&b).hex()
 }
}
fn triad_cli(mode:&str,input:&str,output:&str)->io::Result<()>{
 triad_check();
 let enc=matches!(mode,"triad-absolute"|"triad-relative");
 let mut r=std::io::BufReader::new(std::fs::File::open(input)?);
 let mut w=std::io::BufWriter::new(std::fs::OpenOptions::new().write(true).create_new(true).open(output)?);
 let (relative,n,target)=if enc{
  let(n,h)=cont_hash(input)?;assert_eq!(n,1_000_000_000);let h=cont_unhex(&h)?;let rel=mode=="triad-relative";
  w.write_all(TRIAD_MAGIC)?;w.write_all(&[u8::from(rel)])?;w.write_all(&n.to_le_bytes())?;w.write_all(&h)?;(rel,n,h)
 }else{
  assert_eq!(mode,"triad-decode");assert_eq!(&cont_take::<8>(&mut r)?,TRIAD_MAGIC);
  let rel=cont_take::<1>(&mut r)?[0];assert!(rel<2);let n=u64::from_le_bytes(cont_take::<8>(&mut r)?);
  assert_eq!(n,1_000_000_000);(rel==1,n,cont_take::<32>(&mut r)?)
 };
 let mut m=TriadModel::new(relative);let mut h=room_core::Sha256::new();let mut b=vec![0;W];let mut left=n;
 while left>0{
  let len=left.min(W as u64) as usize;let raw=&mut b[..len];
  if enc{
   r.read_exact(raw)?;let mut e=OnlineEnc::new();for &x in raw.iter(){m.encode(x,&mut e);}
   let z=e.finish();w.write_all(&(z.len() as u32).to_le_bytes())?;w.write_all(&sha256(raw).0)?;w.write_all(&z)?;
  }else{
   let size=cont_u32(&mut r)?;assert!(size>=4&&size<=16*len+16);let target=cont_take::<32>(&mut r)?;
   let mut z=vec![0;size];r.read_exact(&mut z)?;let mut d=OnlineDec::new(&z);
   for x in raw.iter_mut(){*x=m.decode(&mut d);}assert_eq!(sha256(raw).0,target);w.write_all(raw)?;
  }
  h.update(raw);left-=len as u64;
 }
 assert_eq!(r.read(&mut [0;1])?,0);assert_eq!(cont_unhex(&h.hex())?,target);w.flush()?;
 assert_eq!(m.counts.iter().sum::<u64>(),n);
 println!("TRIADIC_CORPUS|status=PASS|raw={n}|relative={}|stay={}|forward={}|reverse={}|state_sha256={}|quotient_charged=1|framing_charged=1|json=0",u8::from(relative),m.counts[0],m.counts[1],m.counts[2],m.hash());
 Ok(())
}
