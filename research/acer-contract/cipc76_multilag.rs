#![forbid(unsafe_code)]
use std::{fs,io};
const LAGS:[usize;25]=[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,27,30,60,81,90,243,729,2187,6561];
const N:usize=531441;
#[derive(Clone,Copy,Debug)]
struct Law { mode:u64, lag:usize, slope:i64, offset:i64 }
impl Law {
 fn history(self)->usize {self.lag*match self.mode {0=>0,1|2=>1,3|4=>2,5|6=>3,_=>panic!("mode")}}
 fn predict(self,v:&[i64],i:usize)->i64 {
  if self.mode==0{return 0;}
  let k=self.lag;let x=v[i-k];
  match self.mode {
   1=>x,
   2=>((i128::from(self.slope)*i128::from(x)+i128::from(self.offset))/1024) as i64,
   3=>(x+v[i-2*k])/2,
   4=>x+(x-v[i-2*k])/2,
   5=>{let mut a=[x,v[i-2*k],v[i-3*k]];a.sort_unstable();a[1]},
   6=>{let y=v[i-2*k];let z=v[i-3*k];let d=x-y;let e=y-z;
       if d.signum()==e.signum(){x+d.signum()*d.abs().min(e.abs())}else{x}},
   _=>panic!("mode")
  }
 }
}
fn fit(v:&[i64],k:usize,end:usize)->Law{
 let (mut sx,mut sy,mut xx,mut xy)=(0i128,0i128,0i128,0i128);let n=(end-k) as i128;
 for i in k..end {let x=i128::from(v[i-k]);let y=i128::from(v[i]);sx+=x;sy+=y;xx+=x*x;xy+=x*y;}
 let den=n*xx-sx*sx;
 let slope=if den==0{0}else{((n*xy-sx*sy)*1024/den).clamp(-4096,4096)};
 Law{mode:2,lag:k,slope:slope as i64,offset:((sy*1024-slope*sx)/n) as i64}
}
fn zig(x:i64)->u64{((x as u64)<<1)^((x>>63) as u64)}
fn width(x:i64)->usize{let mut n=zig(x);let mut w=1;while n>=128{n>>=7;w+=1;}w}
fn put(b:&mut Vec<u8>,x:i64){let mut n=zig(x);while n>=128{b.push((n as u8)|128);n>>=7;}b.push(n as u8);}
fn take(b:&[u8],i:&mut usize)->i64{let mut n=0u64;for s in (0..64).step_by(7){let x=b[*i];*i+=1;n|=u64::from(x&127)<<s;if x<128{return ((n>>1) as i64)^-((n&1) as i64);}}panic!("varint")}
fn cost(v:&[i64],l:Law,start:usize,end:usize)->usize{
 48+v[start-l.history()..start].iter().map(|&x|width(x)).sum::<usize>()+
 (start..end).map(|i|width(v[i]-l.predict(v,i))).sum::<usize>()
}
fn error(v:&[i64],l:Law,start:usize)->u128{
 (start..v.len()).map(|i|u128::from((v[i]-l.predict(v,i)).unsigned_abs())).sum()
}
fn pack(v:&[i64],l:Law,start:usize)->Vec<u8>{
 let mut b=b"WAVEML01".to_vec();
 for x in [l.mode,l.lag as u64,l.slope as u64,l.offset as u64,(v.len()-start) as u64]{b.extend(x.to_le_bytes());}
 for &x in &v[start-l.history()..start]{put(&mut b,x);}
 for i in start..v.len(){put(&mut b,v[i]-l.predict(v,i));}b
}
fn unpack(b:&[u8])->Vec<i64>{
 assert_eq!(&b[..8],b"WAVEML01");let get=|i:usize|u64::from_le_bytes(b[i..i+8].try_into().unwrap());
 let l=Law{mode:get(8),lag:get(16) as usize,slope:get(24) as i64,offset:get(32) as i64};let n=get(40) as usize;
 assert!(l.mode<=6&&(1..=6561).contains(&l.lag)&&n<=N);
 let h=l.history();let mut v=Vec::with_capacity(n+h);let mut i=48;
 for _ in 0..h{v.push(take(b,&mut i));}
 for j in h..h+n{v.push(l.predict(&v,j)+take(b,&mut i));}
 assert_eq!(i,b.len());v.split_off(h)
}
fn raw(v:&[i64])->Vec<u8>{v.iter().flat_map(|x|x.to_le_bytes()).collect()}
fn main()->io::Result<()>{
 let a:Vec<String>=std::env::args().collect();assert_eq!(a.len(),4);
 if a[1]=="play"{return fs::write(&a[3],raw(&unpack(&fs::read(&a[2])?)));}
 assert_eq!(a[1],"fit");let b=fs::read(&a[2])?;assert_eq!(b.len(),N*48);fs::create_dir_all(&a[3])?;
 for channel in 0..6{
  let v:Vec<i64>=b.chunks_exact(48).map(|r|i64::from_le_bytes(r[channel*8..channel*8+8].try_into().unwrap())).collect();
  let train=v.len()/2;let test=v.len()*3/4;
  let mut best=Law{mode:0,lag:1,slope:0,offset:0};let mut bc=cost(&v,best,train,test);
  let mut extra=Law{mode:3,lag:1,slope:0,offset:0};let mut ec=cost(&v,extra,train,test);
  for lag in LAGS{
   for l in [Law{mode:1,lag,slope:0,offset:0},fit(&v,lag,train)]{
    let c=cost(&v,l,train,test);if c<bc{best=l;bc=c;}
   }
   for mode in 3..=6{let l=Law{mode,lag,slope:0,offset:0};let c=cost(&v,l,train,test);if c<ec{extra=l;ec=c;}}
  }
  let p=pack(&v,best,test);let q=pack(&v,extra,test);
  assert_eq!(p.len(),cost(&v,best,test,v.len()));assert_eq!(q.len(),cost(&v,extra,test,v.len()));
  assert_eq!(unpack(&p),v[test..]);assert_eq!(unpack(&q),v[test..]);
  let prefix=format!("{}/channel-{channel}",a[3]);
  fs::write(format!("{prefix}-baseline.law"),&p)?;fs::write(format!("{prefix}-multi.law"),&q)?;
  fs::write(format!("{prefix}.expected"),raw(&v[test..]))?;
  let be=error(&v,best,test);let ee=error(&v,extra,test);
  println!("MULTILAG|channel={channel}|base_mode={}|base_lag={}|multi_mode={}|multi_lag={}|val_base={bc}|val_multi={ec}|test_base={}|test_multi={}|test_abs_base={be}|test_abs_multi={ee}|selected_multi={}|gain_pass={}|json=0",best.mode,best.lag,extra.mode,extra.lag,p.len(),q.len(),u8::from(ec<bc),u8::from(ec<bc&&q.len()<p.len()));
 }
 Ok(())
}
#[cfg(test)]
mod tests{
 use super::*;
 #[test]fn codec(){let v:Vec<i64>=(0..1000).map(|i|i%7-3).collect();for mode in 0..=6{let l=Law{mode,lag:3,slope:1024,offset:0};let b=pack(&v,l,750);assert_eq!(b.len(),cost(&v,l,750,1000));assert_eq!(unpack(&b),v[750..]);}}
 #[test]fn varints(){let mut b=Vec::new();for x in [0,-1,1,i64::MIN,i64::MAX]{put(&mut b,x);}let mut i=0;for x in [0,-1,1,i64::MIN,i64::MAX]{assert_eq!(take(&b,&mut i),x);}}
}
