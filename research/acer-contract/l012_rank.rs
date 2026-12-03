#![forbid(unsafe_code)]
// Source-derived evaluation-mode two-node GCN adapter.
// Q16 logit/ranking scores; no softmax needed for monotonic ranking.
use std::io::{self,BufRead};
const S:i128=65536;
struct Linear {w:Vec<i64>,b:Vec<i64>,n:usize}
impl Linear{
 fn read(v:&mut impl Iterator<Item=i64>,rows:usize,n:usize)->Self{
  let w:Vec<_>=v.take(rows*n).collect();let b:Vec<_>=v.take(rows).collect();
  assert_eq!(w.len(),rows*n);assert_eq!(b.len(),rows);Self{w,b,n}
 }
 fn run(&self,x:&[i64])->Vec<i64>{
  assert_eq!(x.len(),self.n);
  self.w.chunks_exact(self.n).zip(&self.b).map(|(w,&b)|{
   let sum=w.iter().zip(x).map(|(&a,&z)|i128::from(a)*i128::from(z)).sum::<i128>();
   i64::try_from(sum/S+i128::from(b)).unwrap()
  }).collect()
 }
}
fn relu(mut v:Vec<i64>)->Vec<i64>{v.iter_mut().for_each(|x|*x=(*x).max(0));v}
fn mix(a:&[i64],b:&[i64])->Vec<i64>{
 a.iter().zip(b).map(|(&a,&b)|((i128::from(a)*46341)/S+(i128::from(b)*32768)/S) as i64).collect()
}
struct Model{kind:u8,c1:Linear,c2:Linear,f1:Linear,f2:Linear,f3:Option<Linear>,proto:Vec<i64>}
impl Model{
 fn load(path:&str)->io::Result<Self>{
  let b=std::fs::read(path)?;assert_eq!(&b[..8],b"Q16L0121");assert_eq!((b.len()-9)%4,0);
  let kind=b[8];let mut v=b[9..].chunks_exact(4).map(|x|i64::from(i32::from_le_bytes(x.try_into().unwrap())));
  let c1=Linear::read(&mut v,64,6);let c2=Linear::read(&mut v,64,64);
  let f1=Linear::read(&mut v,64,128);
  let (f2,f3,proto)=match kind{
    0=>(Linear::read(&mut v,1,64),None,vec![]),
    1=>{let f=Linear::read(&mut v,64,64);let p:Vec<_>=v.by_ref().take(384).collect();assert_eq!(p.len(),384);(f,None,p)},
    2=>(Linear::read(&mut v,32,64),Some(Linear::read(&mut v,2,32)),vec![]),
    _=>panic!("invalid model")
  };
  assert!(v.next().is_none());Ok(Self{kind,c1,c2,f1,f2,f3,proto})
 }
 fn score(&self,a:&[i64],b:&[i64])->i128{
  let h0=relu(self.c1.run(a));let h1=relu(self.c1.run(&mix(a,b)));
  let mut z=self.c2.run(&h0);z.extend(self.c2.run(&mix(&h0,&h1)));
  let h=relu(self.f1.run(&z));
  match self.kind{
   0=>i128::from(self.f2.run(&h)[0]),
   1=>{let e=self.f2.run(&h);let d:Vec<_>=self.proto.chunks_exact(64).map(|p|p.iter().zip(&e).map(|(&a,&b)|{let t=i128::from(a)-i128::from(b);t*t}).sum::<i128>()).collect();
       *d[..3].iter().min().unwrap()-*d[3..].iter().min().unwrap()},
   2=>{let logits=self.f3.as_ref().unwrap().run(&relu(self.f2.run(&h)));i128::from(logits[1])-i128::from(logits[0])},
   _=>unreachable!()
  }
 }
}
fn main()->io::Result<()>{
 let args:Vec<_>=std::env::args().skip(1).collect();assert!(!args.is_empty());
 let models:Vec<_>=args.iter().map(|p|Model::load(p)).collect::<io::Result<_>>()?;
 for line in io::stdin().lock().lines(){
  let line=line?;let a:Vec<i64>=line.split_whitespace().map(|s|s.parse().unwrap()).collect();assert_eq!(a.len(),12);
  assert!(a.iter().all(|&x|(0..=65536).contains(&x)));
  let scores:Vec<_>=models.iter().map(|m|m.score(&a[..6],&a[6..]).to_string()).collect();
  println!("{}",scores.join(" "));
 }
 Ok(())
}
