//! Exact coordinate-permutation representation of the existing 40 operators.
//! No inferred arbitrary-function equivalence; valid only for this catalog
//! and a fixed symbol width and length.
#![forbid(unsafe_code)]
#[path="../joined-quant/omega_operator_catalog.rs"]
mod omega_operator_catalog;
use omega_operator_catalog::{apply_symbols,invert_symbols,OPERATORS};
use std::{collections::{BTreeMap,BTreeSet},fs,io,path::Path};
type Map=Vec<usize>;
fn bad()->io::Error{io::Error::new(io::ErrorKind::InvalidData,"invalid coordinate transform")}
fn need(x:bool)->io::Result<()>{if x{Ok(())}else{Err(bad())}}
fn direct(id:u8,bits:u8,x:&[u16],inverse:bool)->io::Result<Vec<u16>>{
 if inverse{invert_symbols(id,bits,x)}else{apply_symbols(id,bits,x)}.map_err(|_|bad())
}
fn apply(p:&Map,bits:u8,x:&[u16])->io::Result<Vec<u16>>{
 let w=usize::from(bits);need(p.len()==x.len()*w&&x.iter().all(|&v|v<(1u16<<bits)))?;
 let mut y=vec![0u16;x.len()];
 for (i,&j) in p.iter().enumerate(){
  need(j<p.len())?;
  y[i/w]|=((x[j/w]>>(j%w))&1)<<(i%w);
 }
 Ok(y)
}
// Each original operator is a bit-coordinate permutation by inspection of
// the catalog (reverse, half-swap, per-half reverse, rotate, gather/scatter).
// Distinct binary coordinate labels recover the entire permutation.
fn recover(id:u8,bits:u8,n:usize,inverse:bool)->io::Result<Map>{
 let w=usize::from(bits);let count=n*w;let mut p=vec![0;count];
 let mut plane=0;
 while (1usize<<plane)<count{
  let mut x=vec![0u16;n];
  for j in 0..count{x[j/w]|=(((j>>plane)&1) as u16)<<(j%w);}
  let y=direct(id,bits,&x,inverse)?;need(y.len()==n)?;
  for i in 0..count{p[i]|=usize::from((y[i/w]>>(i%w))&1)<<plane;}
  plane+=1;
 }
 let mut seen=BTreeSet::new();
 need(p.iter().all(|&j|j<count&&seen.insert(j)))?;
 Ok(p)
}
// out[i]=in[p[i]]. Apply first a, then b.
fn compose(a:&Map,b:&Map)->Map{b.iter().map(|&i|a[i]).collect()}
fn inverse(p:&Map)->Map{let mut q=vec![0;p.len()];for(i,&j)in p.iter().enumerate(){q[j]=i;}q}
fn fixture(bits:u8,n:usize)->Vec<u16>{
 let mask=(1u16<<bits)-1;
 (0..n).map(|i|((i as u16).wrapping_mul(7919).wrapping_add(17)^(i as u16).rotate_left(5))&mask).collect()
}
fn certify_context(bits:u8,n:usize,real:&[Vec<u16>],out:&mut Vec<u8>)->io::Result<()>{
 let id:Map=(0..n*usize::from(bits)).collect();
 let x=fixture(bits,n);
 let mut maps=Vec::new();let mut inverse_maps=Vec::new();
 for spec in OPERATORS{
  let p=recover(spec.id,bits,n,false)?;let q=recover(spec.id,bits,n,true)?;
  need(inverse(&p)==q&&compose(&p,&q)==id&&compose(&q,&p)==id)?;
  need(apply(&p,bits,&x)?==direct(spec.id,bits,&x,false)?)?;
  need(apply(&q,bits,&x)?==direct(spec.id,bits,&x,true)?)?;
  for sample in real{
   let y=direct(spec.id,bits,sample,false)?;
   need(apply(&p,bits,sample)?==y&&apply(&q,bits,&y)?==*sample)?;
  }
  maps.push(p);inverse_maps.push(q);
 }
 let mut pool:BTreeMap<Map,usize>=BTreeMap::new();
 let mut unique_base=BTreeSet::new();
 for p in maps.iter().chain(&inverse_maps){unique_base.insert(p.clone());}
 let mut identity=0;let mut rnq=0;
 let mut serial=Vec::new();
 // All ordered pairs of forward transforms; exact map identity determines
 // equivalent compositions, not agreement on a particular payload.
 for a in 0..40usize{
  for b in 0..40usize{
   let p=compose(&maps[a],&maps[b]);
   let y=direct(b as u8,bits,&direct(a as u8,bits,&x,false)?,false)?;
   need(apply(&p,bits,&x)?==y)?;
   if a<8&&b<8{need(p==maps[a^b])?;rnq+=1;}
   if p==id{identity+=1;}
   let next=pool.len();let index=*pool.entry(p).or_insert(next);
   serial.push(index);
  }
 }
 // Include the actual maps in the receipt, in first-seen order.
 let mut by_id=vec![Vec::new();pool.len()];
 for (p,i) in pool{by_id[i]=p;}
 writeln_to(out,format!("CONTEXT {bits} {n} {} {} {identity} {rnq} {}",unique_base.len(),by_id.len(),real.len()));
 for (i,p) in by_id.iter().enumerate(){
  writeln_to(out,format!("MAP {i} {}",p.iter().map(usize::to_string).collect::<Vec<_>>().join(",")));
 }
 writeln_to(out,format!("PAIRS {}",serial.iter().map(usize::to_string).collect::<Vec<_>>().join(",")));
 println!("OMEGA_CONTEXT|bits={bits}|symbols={n}|base_views=80|unique_base={}|pairs=1600|unique_pair_maps={}|identity_pairs={identity}|rnq={rnq}|real_samples={}",unique_base.len(),by_id.len(),real.len());
 Ok(())
}
fn writeln_to(out:&mut Vec<u8>,s:String){out.extend(s.trim_end().as_bytes());out.push(b'\n');}
fn main()->io::Result<()>{
 let args:Vec<_>=std::env::args().collect();need(args.len()==3)?;
 let src=Path::new(&args[1]);let dest=Path::new(&args[2]);
 let mut real:BTreeMap<usize,Vec<Vec<u16>>>=BTreeMap::new();
 let mut entries=fs::read_dir(src)?.collect::<Result<Vec<_>,_>>()?;
 entries.sort_by_key(|e|e.file_name());need(entries.len()==150)?;
 for e in entries{let b=fs::read(e.path())?;need(!b.is_empty()&&b.len()<=64)?;real.entry(b.len()).or_default().push(b.into_iter().map(u16::from).collect());}
 let mut out=Vec::new();
 let mut contexts=0;let mut samples=0;
 for bits in [6u8,8,10,12]{
  let mut lengths:BTreeSet<usize>=[0,1,2,11,12,13,19,20,21,60,61,64].into_iter().collect();
  if bits==8{lengths.extend(real.keys().copied());}
  for n in lengths{
   let r=if bits==8{real.get(&n).map_or(&[][..],Vec::as_slice)}else{&[][..]};
   certify_context(bits,n,r,&mut out)?;contexts+=1;samples+=r.len();
  }
 }
 need(samples==150)?;
 fs::write(dest,out)?;
 println!("OMEGA_COORDINATE|contexts={contexts}|real_samples={samples}|operators=40|inverse=PASS|ordered_compositions=PASS|status=PASS");
 Ok(())
}
