//! CIPC18: stable immutable CONCAT registry; exact operand equality.
//! Scope: replay accepted catalogs, not neural training or arbitrary programs.
#![forbid(unsafe_code)]
use std::{collections::{BTreeMap,BTreeSet},fs,io,path::Path,rc::Rc};
type Bytes=Rc<[u8]>;
type Key=(Bytes,Bytes);
fn bad()->io::Error{io::Error::new(io::ErrorKind::InvalidData,"invalid collective identity")}
fn need(x:bool)->io::Result<()>{if x{Ok(())}else{Err(bad())}}
struct Reader<'a>{b:&'a[u8],p:usize}
impl<'a> Reader<'a>{
 fn take(&mut self,n:usize)->io::Result<&'a[u8]>{let q=self.p.checked_add(n).ok_or_else(bad)?;let v=self.b.get(self.p..q).ok_or_else(bad)?;self.p=q;Ok(v)}
 fn u16(&mut self)->io::Result<usize>{Ok(usize::from(u16::from_le_bytes(self.take(2)?.try_into().map_err(|_|bad())?)))}
 fn done(&self)->io::Result<()>{need(self.p==self.b.len())}
}
fn put(v:&mut Vec<u8>,n:usize)->io::Result<()>{v.extend(u16::try_from(n).map_err(|_|bad())?.to_le_bytes());Ok(())}
fn join(a:&Bytes,b:&Bytes)->io::Result<Bytes>{
 let n=a.len().checked_add(b.len()).ok_or_else(bad)?;
 need(n<=160&&n>0)?;
 let mut v=Vec::with_capacity(n);v.extend_from_slice(a);v.extend_from_slice(b);Ok(Rc::from(v))
}
fn foundation(g:&[u8])->io::Result<Vec<Bytes>>{
 need(g.len()==3080&&g.starts_with(b"ACERGM01"))?;
 let mut v:Vec<Bytes>=(0..=255u8).map(|x|Rc::from([x])).collect();
 let mut r=Reader{b:g,p:8};
 for _ in 0..768{
  let a=r.u16()?;let b=r.u16()?;
  let z=join(v.get(a).ok_or_else(bad)?,v.get(b).ok_or_else(bad)?)?;
  need(!v.contains(&z))?;v.push(z);
 }
 r.done()?;Ok(v)
}
#[derive(Default)]
struct Registry{ids:BTreeMap<Key,usize>,keys:Vec<Key>,values:Vec<Bytes>,hits:usize,misses:usize,bytes:usize}
impl Registry{
 fn admit(&mut self,key:Key)->io::Result<(usize,Bytes)>{
  if let Some(&id)=self.ids.get(&key){self.hits+=1;return Ok((id,self.values[id].clone()));}
  let value=join(&key.0,&key.1)?;
  let id=self.keys.len();need(id<65536)?;
  self.bytes+=value.len();self.misses+=1;
  self.ids.insert(key.clone(),id);self.keys.push(key);self.values.push(value.clone());Ok((id,value))
 }
 fn save(&self,binding:&[u8])->io::Result<Vec<u8>>{
  let mut out=b"COLREG01".to_vec();out.extend(binding);put(&mut out,self.keys.len())?;
  for (a,b) in &self.keys{put(&mut out,a.len())?;put(&mut out,b.len())?;out.extend_from_slice(a);out.extend_from_slice(b);}
  Ok(out)
 }
}
struct Parsed{maps:Vec<Vec<usize>>,expanded:Vec<Bytes>,calls:usize,bytes:usize}
fn parse(bank:&[u8],base:&[Bytes],binding:&[u8],mut reg:Option<&mut Registry>)->io::Result<Parsed>{
 let mut r=Reader{b:bank,p:0};need(r.take(8)?==b"ACERIX16"&&r.take(32)?==binding)?;
 let depth=r.u16()?;need(depth<=16)?;
 let mut counts=Vec::new();for _ in 0..depth{let n=r.u16()?;need(n>0&&n<=512)?;counts.push(n);}
 need(counts.iter().sum::<usize>()<=1024)?;
 let mut exp=base.to_vec();let mut seen:BTreeSet<Bytes>=exp.iter().cloned().collect();
 let mut maps=Vec::new();let mut calls=0;let mut bytes=0;
 for count in counts{
  let bound=exp.len();let mut level=Vec::new();
  for _ in 0..count{
   let a=r.u16()?;let b=r.u16()?;need(a<bound&&b<bound)?;
   let key=(exp[a].clone(),exp[b].clone());
   calls+=1;bytes+=key.0.len()+key.1.len();
   let (id,value)=match reg.as_deref_mut(){Some(p)=>p.admit(key)?,None=>(0,join(&key.0,&key.1)?)};
   need(seen.insert(value.clone()))?;
   exp.push(value);level.push(id);
  }
  maps.push(level);
 }
 r.done()?;Ok(Parsed{maps,expanded:exp,calls,bytes})
}
fn run(root:&Path,out:&Path)->io::Result<()>{
 let g=fs::read(root.join("glyph.bin"))?;let base=foundation(&g)?;
 let binding_file=fs::read(root.join("000-g1.bank"))?;
 let binding=binding_file.get(8..40).ok_or_else(bad)?;
 let mut reg=Registry::default();fs::create_dir(out)?;
 let mut total_calls=0;let mut total_bytes=0;
 for arm in ["g1","isolated","exchange"]{
  let old=reg.keys.clone();let h=reg.hits;let m=reg.misses;let c=reg.bytes;
  let mut maps=b"COLMAP01".to_vec();maps.extend(binding);put(&mut maps,142)?;
  let mut calls=0;let mut bytes=0;
  for i in 0..142{
   let bank=fs::read(root.join(format!("{i:03}-{arm}.bank")))?;
   let direct=parse(&bank,&base,binding,None)?;
   let pooled=parse(&bank,&base,binding,Some(&mut reg))?;
   need(direct.expanded==pooled.expanded&&direct.calls==pooled.calls&&direct.bytes==pooled.bytes)?;
   calls+=direct.calls;bytes+=direct.bytes;
   put(&mut maps,pooled.maps.len())?;
   for level in pooled.maps{put(&mut maps,level.len())?;for id in level{put(&mut maps,id)?;}}
  }
  need(reg.keys.starts_with(&old)&&calls==reg.hits-h+reg.misses-m)?;
  fs::write(out.join(format!("{arm}.registry")),reg.save(binding)?)?;
  fs::write(out.join(format!("{arm}.maps")),maps)?;
  println!("NATIVE_UNION|arm={arm}|banks=142|baseline_concat={calls}|registry_new={}|registry_hits={}|baseline_concat_bytes={bytes}|registry_concat_bytes={}|stable_ids={}",reg.misses-m,reg.hits-h,reg.bytes-c,reg.keys.len());
  total_calls+=calls;total_bytes+=bytes;
 }
 need(total_calls==reg.hits+reg.misses)?;
 // Distinct order is part of operation identity even if equal outputs.
 let mut p=Registry::default();
 let z:Bytes=Rc::from([0u8]);let zz=join(&z,&z)?;
 let (a,v)=p.admit((z.clone(),zz.clone()))?;
 let (b,w)=p.admit((zz.clone(),z.clone()))?;
 need(a!=b&&v==w)?;
 let (a2,v2)=p.admit((z.clone(),zz))?;
 need(a==a2&&Rc::ptr_eq(&v,&v2)&&p.misses==2&&p.hits==1)?;
 println!("NATIVE_UNION_TOTAL|baseline_concat={total_calls}|registry_new={}|registry_hits={}|baseline_concat_bytes={total_bytes}|registry_concat_bytes={}|ordered_identity_control=PASS|status=PASS",reg.misses,reg.hits,reg.bytes);
 Ok(())
}
fn main()->io::Result<()>{let a:Vec<_>=std::env::args().collect();need(a.len()==3)?;run(Path::new(&a[1]),Path::new(&a[2]))}
