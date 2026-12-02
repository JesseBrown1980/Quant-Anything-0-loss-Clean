#![forbid(unsafe_code)]
// Source-derived ideal (before JS decimal rounding) default G3 JL projection.
// Source: Acer dfc871e9007e4042ab0adbd8dc38575a6e5ad6d0.
// Eight bounded integer envelope fields, default six rows, Q10000 output.
// Mask sign is caller-supplied. No personal mask labels or runtime I/O.
use std::io::{self, BufRead};
const MATRIX: [[i128;8];6] = [
 [0,0,0,0,-1,0,-1,0],
 [1,0,-1,0,1,0,0,0],
 [0,0,0,0,0,0,0,-1],
 [1,-1,-1,0,-1,0,-1,-1],
 [0,0,0,0,1,-1,1,0],
 [0,1,0,0,-1,0,0,0],
];
fn square(x:i128)->u128 { (x*x) as u128 }
fn score(fields:[i128;8],mask:bool)->Option<i128>{
 if fields.iter().any(|&x| !(-(1_i128<<42)..=(1_i128<<42)).contains(&x)){return None;}
 let norm:u128=fields.iter().map(|&x|square(x)).sum();
 let projected:u128=MATRIX.iter().map(|row|square(row.iter().zip(fields).map(|(&a,b)|a*b).sum())).sum();
 // Since the default target dimension is 6, squared magnitude = 3P/(6N)=P/(2N).
 let magnitude=if norm==0 || projected==0 {10} else {
   let numerator=projected*100_000_000;
   let denominator=2*norm;
   let (mut lo,mut hi)=(0_u128,50_000_u128);
   assert!(hi*hi*denominator>numerator);
   while hi-lo>1{
      let mid=(lo+hi)/2;
      if mid*mid*denominator<=numerator{lo=mid;}else{hi=mid;}
   }
   lo as i128
 };
 Some(if mask{-magnitude}else{magnitude})
}
fn main()->io::Result<()>{
 for line in io::stdin().lock().lines(){
  let line=line?;
  let items:Vec<i128>=line.split_whitespace().map(|x|x.parse::<i128>().expect("integer input")).collect();
  assert_eq!(items.len(),9);
  assert!(items[8]==0||items[8]==1);
  let fields:[i128;8]=items[..8].try_into().unwrap();
  println!("{}",score(fields,items[8]==1).expect("bounded envelope"));
 }
 Ok(())
}
