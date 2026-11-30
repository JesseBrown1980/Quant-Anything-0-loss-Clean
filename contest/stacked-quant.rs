#![forbid(unsafe_code)]
// Generalized packed Q-PRISM rung. A w-bit address is (parent << 2)|child.
// The original 10-bit Q-PRISM glyph convention is big endian; widths 14 and
// 12 are new extensions of that convention, not pre-existing source functions.
use std::{env,fs};
struct Bits<'a>{data:&'a [u8],at:usize}
impl<'a> Bits<'a>{
    fn read(&mut self,n:usize)->u32{
        let mut value=0;
        let mut left=n;
        while left!=0{
            let off=self.at%8;let take=left.min(8-off);
            let byte=self.data.get(self.at/8).copied().unwrap_or(0);
            let digit=(u32::from(byte)>>(8-off-take))&((1<<take)-1);
            value=(value<<take)|digit;self.at+=take;left-=take;
        }
        value
    }
}
struct Packed{data:Vec<u8>,buf:u32,bits:usize}
impl Packed{
    fn new(n:usize)->Self{Self{data:Vec::with_capacity(n),buf:0,bits:0}}
    fn push(&mut self,v:u32,w:usize){
        assert!(v<(1<<w));self.buf=(self.buf<<w)|v;self.bits+=w;
        while self.bits>=8{self.bits-=8;self.data.push((self.buf>>self.bits) as u8);}
        self.buf&=(1<<self.bits)-1;
    }
    fn finish(mut self)->Vec<u8>{if self.bits!=0{self.data.push((self.buf<<(8-self.bits)) as u8);}self.data}
}
fn valid_width(w:usize){assert!([14,12,10].contains(&w));}
fn split(data:&[u8],w:usize)->(Vec<u8>,Vec<u8>){
    valid_width(w);let n=(data.len()*8).div_ceil(w);
    let mut r=Bits{data,at:0};let mut p=Packed::new((n*(w-2)).div_ceil(8));let mut q=Packed::new((n*2).div_ceil(8));
    for _ in 0..n{let x=r.read(w);p.push(x>>2,w-2);q.push(x&3,2);}
    (p.finish(),q.finish())
}
fn padding_ok(data:&[u8],bits:usize)->bool{
    data.len()==bits.div_ceil(8) && (bits%8==0||data.last().is_some_and(|b|b&((1<<(8-bits%8))-1)==0))
}
fn join(p:&[u8],q:&[u8],w:usize,bytes:usize)->Result<Vec<u8>,&'static str>{
    valid_width(w);if bytes>1_000_000_000{return Err("length");}
    let bits=bytes.checked_mul(8).ok_or("length")?;let n=bits.div_ceil(w);
    if !padding_ok(p,n*(w-2))||!padding_ok(q,n*2){return Err("noncanonical plane length or padding");}
    let mut a=Bits{data:p,at:0};let mut b=Bits{data:q,at:0};let mut out=Packed::new(bytes+2);
    for _ in 0..n{out.push((a.read(w-2)<<2)|b.read(2),w);}
    let mut out=out.finish();if out[bytes..].iter().any(|&x|x!=0){return Err("nonzero input padding");}out.truncate(bytes);Ok(out)
}
fn check(){
    let mut cases=0;
    for w in [14,12,10]{
        for x in 0..(1u32<<w){let mut a=Packed::new(2);a.push(x,w);let a=a.finish();let(p,q)=split(&a,w);assert_eq!(join(&p,&q,w,a.len()).unwrap(),a);cases+=1;}
        for n in 0..=256{let a:Vec<u8>=(0..n).map(|i|((i*7919+n*17)&255) as u8).collect();let(p,q)=split(&a,w);assert_eq!(join(&p,&q,w,n).unwrap(),a);cases+=1;if !q.is_empty(){assert!(join(&p,&q[..q.len()-1],w,n).is_err());}}
    }
    println!("STACK_SPLIT_PASS|cases={cases}|widths=14,12,10|selector_bits=2");
}
fn main(){
    let a:Vec<String>=env::args().collect();
    match a[1].as_str(){
        "check"=>check(),
        "split"=>{let w=a[2].parse().unwrap();let data=fs::read(&a[3]).unwrap();let(p,q)=split(&data,w);fs::write(&a[4],p).unwrap();fs::write(&a[5],q).unwrap();}
        "join"=>{let w=a[2].parse().unwrap();let n=a[3].parse().unwrap();let p=fs::read(&a[4]).unwrap();let q=fs::read(&a[5]).unwrap();fs::write(&a[6],join(&p,&q,w,n).unwrap()).unwrap();}
        _=>panic!("invalid command")
    }
}
