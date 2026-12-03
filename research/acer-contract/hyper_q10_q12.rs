#![forbid(unsafe_code)]
// Source-derived integer adapters of HyperBEHCS Q10/Q11/Q12, default 8 bits.
// Input is explicitly bounded signed integers; no JS floating parity claim.
// Angles use fixed-point atan series; radius code rounding is exact.
use std::io::{self,BufRead};
const S:i128=1_000_000_000_000_000;
const PI:i128=3_141_592_653_589_793;
const L:i128=255;
fn atan_small(x:i128)->i128{
 let x2=x*x/S;
 let mut t=x;let mut out=x;
 for k in 1..40_i128{t=-t*x2/S;out+=t/(2*k+1);}
 out
}
fn atan_unit(x:i128)->i128{
 assert!((0..=S).contains(&x));
 if x>S/2{PI/4+atan_small((x-S)*S/(x+S))}else{atan_small(x)}
}
fn angle(x:i128,y:i128)->i128{
 if y==0{return if x<0{PI}else{0};}
 if x==0{return if y>0{PI/2}else{3*PI/2};}
 let a=x.abs();let b=y.abs();
 let t=if b<=a{atan_unit(b*S/a)}else{PI/2-atan_unit(a*S/b)};
 match (x>0,y>0){(true,true)=>t,(false,true)=>PI-t,(false,false)=>PI+t,(true,false)=>2*PI-t}
}
fn phi(x:i128,y:i128)->u8{
 if x==0{return if y>0{64}else if y<0{191}else{0};}
 if y==0{return if x<0{128}else{0};}
 ((2*L*angle(x,y)+2*PI)/(4*PI)) as u8
}
fn root(n:i128)->i128{
 assert!(n>=0);
 let(mut lo,mut hi)=(0,1);
 while hi*hi<=n{hi*=2;}
 while hi-lo>1{let m=(lo+hi)/2;if m*m<=n{lo=m}else{hi=m}}
 lo
}
fn theta(x:i128,y:i128,z:i128)->u8{
 let r=x*x+y*y;
 if r==0{return if z<0{255}else{0};}
 if z==0{return 128;}
 let k=1_000_000_000_i128;
 let a=angle(z*k,root(r*k*k));
 ((2*L*a+PI)/(2*PI)) as u8
}
fn radial(r:i128,m:i128)->u8{
 if m==0{return 0;}
 let(mut lo,mut hi)=(0,256);
 while hi-lo>1{
  let k=(lo+hi)/2;
  if (2*k-1)*(2*k-1)*m<=4*L*L*r{lo=k}else{hi=k}
 }
 lo as u8
}
fn turbo(v:&[i128])->Vec<u8>{
 let a=*v.iter().min().unwrap();let b=*v.iter().max().unwrap();
 if a==b{return vec![0;v.len()];}
 v.iter().map(|&x|((2*L*(x-a)+b-a)/(2*(b-a))) as u8).collect()
}
fn polar(v:&[i128])->(Vec<u8>,i128){
 let pairs:Vec<_>=v.chunks(2).map(|c|(c[0],*c.get(1).unwrap_or(&0))).collect();
 let m=pairs.iter().map(|&(x,y)|x*x+y*y).max().unwrap();
 (pairs.iter().flat_map(|&(x,y)|[radial(x*x+y*y,m),phi(x,y)]).collect(),m)
}
fn triple(v:&[i128])->(Vec<u8>,i128){
 let triples:Vec<_>=v.chunks(3).map(|c|(c[0],*c.get(1).unwrap_or(&0),*c.get(2).unwrap_or(&0))).collect();
 let m=triples.iter().map(|&(x,y,z)|x*x+y*y+z*z).max().unwrap();
 (triples.iter().flat_map(|&(x,y,z)|[radial(x*x+y*y+z*z,m),theta(x,y,z),phi(x,y)]).collect(),m)
}
fn hex(v:&[u8])->String{v.iter().map(|x|format!("{x:02x}")).collect()}
fn main()->io::Result<()>{
 for line in io::stdin().lock().lines(){
  let line=line?;
  let v:Vec<i128>=line.split_whitespace().map(|x|x.parse().expect("integer")).collect();
  assert!(!v.is_empty()&&v.len()<=256&&v.iter().all(|&x|(-32767..=32767).contains(&x)));
  let t=turbo(&v);let(p,pm)=polar(&v);let(q,qm)=triple(&v);
  println!("{} {} {} {} {} {} {}",hex(&t),hex(&p),hex(&q),v.iter().min().unwrap(),v.iter().max().unwrap(),pm,qm);
 }
 Ok(())
}
