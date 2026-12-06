//! Experimental Brown triple-shadow adapter, not an original ledger port.
#![forbid(unsafe_code)]
#[path="../joined-quant/omega_operator_catalog.rs"]
mod operators;
use std::{collections::BTreeMap,fs,io,path::Path};
type Map=Vec<usize>;
const LANES:[[usize;3];6]=[[0,1,2],[2,0,1],[1,2,0],[0,2,1],[2,1,0],[1,0,2]];
fn inv(p:&[usize])->Map{let mut q=vec![0;p.len()];for(i,&j)in p.iter().enumerate(){q[j]=i;}q}
fn comp(a:&[usize],b:&[usize])->Map{b.iter().map(|&i|a[i]).collect()}
fn conjugate(p:&[usize],t:&[usize])->Map{comp(&comp(&inv(t),p),t)}
fn lane(w:usize,n:usize,s:usize)->Map{(0..w*n).map(|i|{let j=i/w;((j/3)*3+LANES[s][j%3])*w+i%w}).collect()}
fn direct(id:u8,w:u8,x:&[u16])->Vec<u16>{operators::apply_symbols(id,w,x).expect("valid symbols")}
fn recover(id:u8,w:u8,n:usize)->Map{
 let width=usize::from(w);let count=n*width;let mut p=vec![0;count];
 for k in 0..16{
  if 1usize<<k>=count{break;}
  let mut x=vec![0u16;n];for j in 0..count{x[j/width]|=(((j>>k)&1) as u16)<<(j%width);}
  let y=direct(id,w,&x);
  for i in 0..count{p[i]|=usize::from((y[i/width]>>(i%width))&1)<<k;}
 }
 let mut sorted=p.clone();sorted.sort_unstable();assert_eq!(sorted,(0..count).collect::<Map>());p
}
fn witness(x:[i64;3])->[i64;3]{let s=x.iter().sum::<i64>();[s,3*x[0]-s,3*x[1]-s]}
fn restore(v:[i64;3],lo:i64,hi:i64)->Option<[i64;3]>{
 let [s,a,b]=v;let d=[a,b,-a-b];let mut out=[0;3];
 for i in 0..3{let t=s+d[i];if t%3!=0{return None;}out[i]=t/3;if !(lo..=hi).contains(&out[i]){return None;}}
 Some(out)
}
fn put(b:&mut Vec<u8>,v:usize){b.extend(u16::try_from(v).expect("bounded").to_le_bytes());}
fn main()->io::Result<()>{
 let a:Vec<_>=std::env::args().collect();assert_eq!(a.len(),2);let out=Path::new(&a[1]);fs::create_dir(out)?;
 let mut triples=0;
 for a in -1..=1{for b in -1..=1{for c in -1..=1{
  let x=[a,b,c];assert_eq!(restore(witness(x),-1,1),Some(x));triples+=1;
 }}}
 assert_eq!(triples,27);assert_eq!(restore([0,1,0],-1,1),None);
 let mut total=0;let mut identities=0;
 for w in [6u8,8,10,12]{for n in [3usize,6,12,21,60,63]{
  let width=usize::from(w);let count=width*n;let id:Map=(0..count).collect();
  let ts:Vec<_>=(0..6).map(|s|lane(width,n,s)).collect();
  assert_eq!(comp(&comp(&ts[1],&ts[1]),&ts[1]),id);
  assert_eq!(comp(&ts[3],&ts[3]),id);
  for t in &ts{for u in &ts{assert!(ts.contains(&comp(t,u)));}}
  let base:Vec<_>=(0..40).map(|i|recover(i,w,n)).collect();
  let mut distinct=BTreeMap::<Map,usize>::new();let mut centers=BTreeMap::<Map,usize>::new();
  let mut center_rows=Vec::new();let mut refs=Vec::new();let mut witnesses=0;
  for p in &base{for q in &base{
   let map=comp(p,q);let next=distinct.len();distinct.entry(map.clone()).or_insert(next);
   let orbit:Vec<_>=ts.iter().map(|t|conjugate(&map,t)).collect();
   let center=orbit.iter().min().unwrap().clone();
   let next=centers.len();let idx=*centers.entry(center.clone()).or_insert_with(||{center_rows.push(center.clone());next});
   let selector=ts.iter().position(|t|conjugate(&center,t)==map).expect("closed orbit");
   assert_eq!(conjugate(&center,&ts[selector]),map);
   for k in 0..count{
    let x=[orbit[0][k] as i64,orbit[1][k] as i64,orbit[2][k] as i64];
    assert_eq!(restore(witness(x),0,count as i64-1),Some(x));witnesses+=1;
   }
   refs.push((idx,selector));if map==id{identities+=1;}
  }}
  // Header: magic,width,length,center count, then centers, then 1600
  // references (u16 center + u8 direction). All metadata charged.
  let mut bytes=b"BROWN020".to_vec();bytes.push(w);put(&mut bytes,n);put(&mut bytes,center_rows.len());
  for p in &center_rows{for &j in p{put(&mut bytes,j);}}
  for (i,s) in refs{put(&mut bytes,i);bytes.push(s as u8);}
  let baseline=13+1600*count*2;
  let exact=13+distinct.len()*count*2+1600*2;
  println!("BROWN_CONTEXT|width={w}|symbols={n}|pairs=1600|exact_maps={}|centers={}|ordered_witnesses={witnesses}|direct_bytes={baseline}|exact_pool_bytes={exact}|shadow_bytes={}",distinct.len(),center_rows.len(),bytes.len());
  fs::write(out.join(format!("{w}-{n}.bin")),bytes)?;total+=1600;
 }}
 println!("BROWN_TRIPLE|trits=27|contexts=24|pairs={total}|identity_pairs={identities}|group=S3|status=PASS");
 Ok(())
}
