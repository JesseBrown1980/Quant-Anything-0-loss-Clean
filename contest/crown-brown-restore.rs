#![forbid(unsafe_code)]
// Restore-only CFQ1 decoder; no encoder, training data or source archive.
use std::{env,fs};
const SIZES:[usize;4]=[256,1024,4096,16384];
const WEIGHTS:usize=128*5*8;
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
struct Node{offset:i32,n:u32}
fn read_u32(b:&[u8],p:&mut usize)->u32{let x=u32::from_le_bytes(b[*p..*p+4].try_into().unwrap());*p+=4;x}
fn read_nodes(b:&[u8],p:&mut usize,n:usize)->Vec<Node>{
    (0..n).map(|_|Node{offset:read_u32(b,p) as i32,n:read_u32(b,p)}).collect()
}
fn put_node(b:&mut Vec<u8>,n:Node){b.extend_from_slice(&n.offset.to_le_bytes());b.extend_from_slice(&n.n.to_le_bytes());}

fn read_varint(b:&[u8],p:&mut usize)->i64{
    let mut z=0u64;
    for shift in (0..=63).step_by(7){
        let x=b[*p];*p+=1;
        if shift==63{assert!(x<=1);}
        z|=u64::from(x&127)<<shift;
        if x&128==0{return ((z>>1) as i64)^-((z&1) as i64);}
    }
    panic!("varint overflow")
}
fn parent(a:&[Node],i:usize)->Node{a[i&(a.len()-1)]}

fn decode_diff(lo:&[Node],b:&[u8],n:usize)->Vec<Node>{
    let mut p=0;
    let out=(0..n).map(|i|{let base=parent(lo,i);
        let offset=i32::try_from(i64::from(base.offset)+read_varint(b,&mut p)).unwrap();
        let count=u32::try_from(i64::from(base.n)+read_varint(b,&mut p)).unwrap();
        Node{offset,n:count}
    }).collect();
    assert_eq!(p,b.len());out
}


fn decode_sparse(lo:&[Node],b:&[u8],n:usize)->Vec<Node>{
    let mut out=(0..n).map(|i|parent(lo,i)).collect::<Vec<_>>();
    let (mut p,mut next)=(0,0usize);
    while p<b.len(){
        let gap=usize::try_from(read_varint(b,&mut p)).unwrap();
        let i=next.checked_add(gap).unwrap();
        assert!(i<n);
        let base=out[i];
        out[i]=Node{
            offset:i32::try_from(i64::from(base.offset)+read_varint(b,&mut p)).unwrap(),
            n:u32::try_from(i64::from(base.n)+read_varint(b,&mut p)).unwrap()
        };
        assert_ne!(base,out[i]);
        next=i+1;
    }
    out
}

fn predicted_offset(p:Node,prior:&[Node],policy:u8)->i32{
    match policy{
        0=>p.offset,
        1=>0,
        2=>prior.last().map_or(p.offset,|v|v.offset),
        3=>{
            let mut x=[p.offset;4];
            for (i,v) in prior.iter().enumerate(){x[i+1]=v.offset;}
            x.sort_unstable();
            ((i64::from(x[1])+i64::from(x[2]))/2) as i32
        }
        _=>panic!("policy")
    }
}

fn decode_conserved(lo:&[Node],b:&[u8],policy:u8,exact:bool)->Vec<Node>{
    let mut out=vec![Node{offset:0,n:0};lo.len()*4];let mut at=0;
    for (i,&p) in lo.iter().enumerate(){
        let mut remaining=i64::from(p.n);let mut prior=Vec::with_capacity(4);
        for j in 0..4{
            let pred=remaining/(4-j) as i64;
            let n=u32::try_from(pred+if exact&&j==3{0}else{read_varint(b,&mut at)}).unwrap();
            let offset=i32::try_from(i64::from(predicted_offset(p,&prior,policy))+read_varint(b,&mut at)).unwrap();
            let child=Node{offset,n};out[i+j*lo.len()]=child;remaining-=i64::from(n);prior.push(child);
        }
    }
    assert_eq!(at,b.len());out
}

fn get_signed(src: &[u8], cursor: &mut usize) -> Result<i128, &'static str> {
    let mut word = 0_u128;
    let mut shift = 0_u32;
    for byte_number in 0..19 {
        let byte = *src.get(*cursor).ok_or("truncated signed field")?;
        *cursor += 1;
        let part = u128::from(byte & 0x7f);
        if part > (u128::MAX >> shift) {
            return Err("signed field overflow");
        }
        word |= part << shift;
        if byte & 0x80 == 0 {
            if byte_number > 0 && part == 0 {
                return Err("noncanonical signed field");
            }
            let magnitude = i128::try_from(word >> 1)
                .map_err(|_| "signed magnitude overflow")?;
            return Ok(if word & 1 == 0 { magnitude } else { -magnitude - 1 });
        }
        shift += 7;
        if shift >= 128 {
            return Err("signed field too wide");
        }
    }
    Err("signed field exceeds 19 bytes")
}

/// One 2D shadow column: center = floor((a+b+c)/3), remainder in 0..2,
/// and two signed separations. The third is the paid closure.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct CenterColumn {
    pub center: i128,
    pub remainder: u8,
    pub negative: i128,
    pub positive: i128,
}
impl CenterColumn {
    pub fn freeze([a, b, c]: [i64; 3]) -> Self {
        let sum = i128::from(a) + i128::from(b) + i128::from(c);
        let center = sum.div_euclid(3);
        Self {
            center,
            remainder: sum.rem_euclid(3) as u8,
            negative: i128::from(a) - center,
            positive: i128::from(b) - center,
        }
    }
    pub fn play(self) -> Result<[i64; 3], &'static str> {
        if self.remainder >= 3 {
            return Err("unpaid or invalid remainder");
        }
        let a = self.center.checked_add(self.negative).ok_or("center overflow")?;
        let b = self.center.checked_add(self.positive).ok_or("center overflow")?;
        let c = self.center.checked_add(i128::from(self.remainder))
            .and_then(|n| n.checked_sub(self.negative))
            .and_then(|n| n.checked_sub(self.positive))
            .ok_or("unpaid closure overflow")?;
        let triple = [
            i64::try_from(a).map_err(|_| "first value outside i64")?,
            i64::try_from(b).map_err(|_| "second value outside i64")?,
            i64::try_from(c).map_err(|_| "third value outside i64")?,
        ];
        if Self::freeze(triple) != self {
            return Err("noncanonical center/closure");
        }
        Ok(triple)
    }
}


fn get_column(b:&[u8],at:&mut usize)->[i64;3]{
    let center=get_signed(b,at).unwrap();let negative=get_signed(b,at).unwrap();let positive=get_signed(b,at).unwrap();
    let remainder=b[*at];*at+=1;
    CenterColumn{center,negative,positive,remainder}.play().unwrap()
}

fn decode_brown(lo:&[Node],b:&[u8])->Vec<Node>{
    let mut at=0;let mut out=vec![Node{offset:0,n:0};lo.len()*4];
    for (i,&p) in lo.iter().enumerate(){
        let counts=get_column(b,&mut at);let offsets=get_column(b,&mut at);
        let base=i64::from(p.n)/4;let mut rem=i64::from(p.n);
        for j in 0..3{
            let n=u32::try_from(base+counts[j]).unwrap();rem-=i64::from(n);
            out[i+j*lo.len()]=Node{n,offset:i32::try_from(i64::from(p.offset)+offsets[j]).unwrap()};
        }
        out[i+3*lo.len()]=Node{n:u32::try_from(rem).unwrap(),offset:i32::try_from(i128::from(p.offset)+get_signed(b,&mut at).unwrap()).unwrap()};
    }
    assert_eq!(at,b.len());out
}


fn play_quant(src:&[u8])->Vec<u8>{
    assert_eq!(&src[..4],b"CFQ1");
    let mut p=12;let mut lo=read_nodes(src,&mut p,256);
    let weights=&src[p..p+WEIGHTS];p+=WEIGHTS;
    let mut out=b"CFR1".to_vec();out.extend_from_slice(&src[4..12]);
    for &n in &lo{put_node(&mut out,n);}
    for &n in &SIZES[1..]{
        let mode=src[p];p+=1;
        let len=read_u32(src,&mut p) as usize;let payload=&src[p..p+len];p+=len;
        let hi=match mode{0=>{assert_eq!(len,n*8);read_nodes(payload,&mut 0usize,n)},1=>decode_diff(&lo,payload,n),2=>decode_sparse(&lo,payload,n),3..=10=>decode_conserved(&lo,payload,(mode-3)%4,mode<7),11=>decode_brown(&lo,payload),_=>panic!("mode")};
        for &v in &hi{put_node(&mut out,v);}
        println!("FROZEN_PLAY|from={}|to={n}|reconstructed_nodes={n}",lo.len());
        lo=hi;
    }
    assert_eq!(p,src.len());out.extend_from_slice(weights);out
}

fn main(){
    let a:Vec<String>=env::args().collect();
    assert_eq!(a.len(),3);
    let src=fs::read(&a[1]).unwrap();
    let out=play_quant(&src);
    fs::write(&a[2],&out).unwrap();
    println!("RESTORE_ONLY|codex_bytes={}|restored_bytes={}",src.len(),out.len());
}
