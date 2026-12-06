// Trime Crown candidate: balanced ternary addresses, Eisenstein shells,
// bijective 27-byte route. No change to frozen CIPC16 predictor.
#![forbid(unsafe_code)]
use std::{fs::{self,File},io::{self,Read,Write,BufReader,BufWriter},process::{Command,Stdio}};
const N:u64=1_000_000_000;
fn chi(n:i64)->i64{match n.rem_euclid(3){0=>0,1=>1,_=>-1}}
fn val(n:usize)->usize{if n==0{return 3}let mut x=n;let mut k=0;while x%3==0{x/=3;k+=1;}k}
fn digits(i:usize)->[i64;3]{
 let mut n=i as i64;if n>13{n-=27;}
 let mut d=[0;3];for v in &mut d{*v=chi(n);n=(n-*v)/3;}assert_eq!(n,0);d
}
fn norm(u:i64,v:i64)->i64{u*u-u*v+v*v}
fn mul(u:i64,v:i64,x:i64,y:i64)->(i64,i64){(u*x-v*y,u*y+v*x-v*y)}
fn key(i:usize)->(i64,i64,i64,i64){
 let [a,b,c]=digits(i);let u=a-c;let v=b-c;(norm(u,v),a+b+c,u,v)
}
fn plan(mode:u8)->Vec<usize>{
 let mut p=(0..27).collect::<Vec<_>>();
 match mode{
  0=>{},
  1=>p.sort_unstable_by_key(|&i|(key(i),i)),
  2=>p.sort_unstable_by_key(|&i|(3-val(i),chi(i as i64),key(i),i)),
  _=>panic!("invalid route")
 }
 let mut seen=p.clone();seen.sort_unstable();assert_eq!(seen,(0..27).collect::<Vec<_>>());p
}
fn route(r:&mut impl Read,w:&mut impl Write,mode:u8,inverse:bool)->io::Result<u64>{
 let p=plan(mode);let mut b=[0u8;27];let mut out=[0u8;27];let mut total=0u64;
 loop{let mut n=0;while n<27{let k=r.read(&mut b[n..])?;if k==0{break}n+=k;}
  if n==0{break}
  if n==27{for (i,&j) in p.iter().enumerate(){if inverse{out[j]=b[i];}else{out[i]=b[j];}}w.write_all(&out)?;}
  else{w.write_all(&b[..n])?;}
  total+=n as u64;
 }
 w.flush()?;Ok(total)
}
fn check(){
 let mut counts=[0u64;5];
 for i in 0..27{
  let [a,b,c]=digits(i);let (q,s,u,v)=key(i);
  assert_eq!((s-u-v)%3,0);let z=(s-u-v)/3;assert_eq!([u+z,v+z,z],[a,b,c]);
  assert_eq!((a+3*b+9*c).rem_euclid(27),i as i64);
  assert_eq!(2*q,(a-b)*(a-b)+(b-c)*(b-c)+(c-a)*(c-a));
  assert_eq!(q,norm(-v,u-v));assert_eq!(q.rem_euclid(3),((u+v)*(u+v)).rem_euclid(3));
  counts[q as usize]+=1;
 }
 assert_eq!(counts,[3,12,0,6,6]);assert_eq!(key(0).0,key(13).0);assert_ne!(key(0).1,key(13).1);
 let mut cases=0u64;
 for u in -8..=8{for v in -8..=8{for x in -8..=8{for y in -8..=8{
  let (a,b)=mul(u,v,x,y);assert_eq!(norm(a,b),norm(u,v)*norm(x,y));cases+=1;
 }}}}
 let mut chars=0u64;
 for m in [3i64,9,27,81,243,729]{assert_eq!((0..m).filter(|&a|chi(a)!=0).count() as i64,2*m/3);
  for a in 0..m{for b in 0..m{assert_eq!(chi(a*b),chi(a)*chi(b));chars+=1;}}
 }
 for mode in 0..=2{for n in 0..=81{let raw=(0..n).map(|i|(i*173+13) as u8).collect::<Vec<_>>();let mut a=Vec::new();let mut b=Vec::new();route(&mut raw.as_slice(),&mut a,mode,false).unwrap();route(&mut a.as_slice(),&mut b,mode,true).unwrap();assert_eq!(raw,b);}}
 println!("TRIME_ALGEBRA|status=PASS|cube=27|norm_checks={cases}|character_checks={chars}|route_checks=246|shells=3,12,0,6,6|center_residual_required=1|json=0");
}
fn u64read(r:&mut impl Read)->io::Result<u64>{let mut a=[0;8];r.read_exact(&mut a)?;Ok(u64::from_le_bytes(a))}
fn play(input:&str,output:&str)->io::Result<()>{
 let mut r=BufReader::new(File::open(input)?);let mut head=[0;9];r.read_exact(&mut head)?;
 assert_eq!(&head[..8],b"TRIMEC01");assert!((1..=2).contains(&head[8]));assert_eq!(u64read(&mut r)?,100);
 fs::create_dir("trime-scratch")?;
 let mut w=BufWriter::new(fs::OpenOptions::new().create_new(true).write(true).open(output)?);let mut total=0;
 for i in 0..100{
  let n=u64read(&mut r)?;assert!((1..=16_000_000).contains(&n));
  let mut f=File::create("trime-scratch/arc")?;assert_eq!(io::copy(&mut (&mut r).take(n),&mut f)?,n);drop(f);
  let status=Command::new("./ix").args(["real-decode","glyph.bin","g2.bank","cold"]).stdin(Stdio::from(File::open("trime-scratch/arc")?)).stdout(Stdio::from(File::create("trime-scratch/decoded")?)).status()?;
  assert!(status.success());let mut back=BufReader::new(File::open("trime-scratch/decoded")?);
  let bytes=route(&mut back,&mut w,head[8],true)?;assert_eq!(bytes,10_000_000);total+=bytes;
  println!("TRIME_RECORD|index={i}|bytes={bytes}|json=0");
 }
 assert_eq!(r.read(&mut [0;1])?,0);assert_eq!(total,N);w.flush()?;fs::remove_dir_all("trime-scratch")?;Ok(())
}
// Original continuous decoder is a separate charged dependency. The route
// is fixed once for the entire corpus, including across predictor frames.
fn continuous_play(input:&str,output:&str)->io::Result<()>{
 let mode=fs::read("mode.bin")?;
 assert_eq!(mode.len(),1);assert!(mode[0]<=2);
 fs::create_dir("trime-cont-scratch")?;
 let status=Command::new("./decoder").args(["continuous-decode","glyph.bin","g2.bank",input,"trime-cont-scratch/routed"]).status()?;
 assert!(status.success());
 let mut r=BufReader::new(File::open("trime-cont-scratch/routed")?);
 let mut w=BufWriter::new(fs::OpenOptions::new().create_new(true).write(true).open(output)?);
 assert_eq!(route(&mut r,&mut w,mode[0],true)?,N);
 drop(w);drop(r);
 fs::remove_dir_all("trime-cont-scratch")?;
 Ok(())
}
fn main()->io::Result<()>{
 let a=std::env::args().collect::<Vec<_>>();
 match a[1].as_str(){
  "check"=>{check();Ok(())},
  "route"|"unroute"=>{let m=a[2].parse::<u8>().unwrap();route(&mut io::stdin().lock(),&mut io::stdout().lock(),m,a[1]=="unroute")?;Ok(())},
  "play"=>play(&a[2],&a[3]),
  "continuous-play"=>continuous_play(&a[2],&a[3]),_=>panic!("mode")
 }
}
