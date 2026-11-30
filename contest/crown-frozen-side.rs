#![forbid(unsafe_code)]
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
fn varint(b:&mut Vec<u8>,v:i64){
    let mut z=((v<<1)^(v>>63)) as u64;
    while z>=128{b.push((z as u8&127)|128);z>>=7;}b.push(z as u8);
}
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
fn encode_diff(lo:&[Node],hi:&[Node])->(Vec<u8>,usize){
    let mut out=Vec::new();let mut equal=0;
    for (i,&v) in hi.iter().enumerate(){
        let base=parent(lo,i);equal+=usize::from(base==v);
        varint(&mut out,i64::from(v.offset)-i64::from(base.offset));
        varint(&mut out,i64::from(v.n)-i64::from(base.n));
    }
    (out,equal)
}
fn decode_diff(lo:&[Node],b:&[u8],n:usize)->Vec<Node>{
    let mut p=0;
    let out=(0..n).map(|i|{let base=parent(lo,i);
        let offset=i32::try_from(i64::from(base.offset)+read_varint(b,&mut p)).unwrap();
        let count=u32::try_from(i64::from(base.n)+read_varint(b,&mut p)).unwrap();
        Node{offset,n:count}
    }).collect();
    assert_eq!(p,b.len());out
}

// A sparse exact child residual stream: gap-coded indices, then two signed
// integer deltas. No residual is needed for a child identical to its parent.
fn encode_sparse(lo:&[Node],hi:&[Node])->Vec<u8>{
    let mut out=Vec::new();let mut next=0;
    for (i,&v) in hi.iter().enumerate(){
        let base=parent(lo,i);
        if v==base{continue;}
        varint(&mut out,(i-next) as i64);
        varint(&mut out,i64::from(v.offset)-i64::from(base.offset));
        varint(&mut out,i64::from(v.n)-i64::from(base.n));
        next=i+1;
    }
    out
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
// The decoder regenerates the canonical parent projection from the 256
// floor. These mismatches measure how far a pure 256-only replay is from
// the actual frozen upper state; no hidden original upper data is used.
fn parent_only(levels:&[Vec<Node>]){
    let mut lo=levels[0].clone();
    for i in 1..4{
        let hi=(0..SIZES[i]).map(|k|parent(&lo,k)).collect::<Vec<_>>();
        let exact=hi.iter().zip(&levels[i]).filter(|(a,b)|a==b).count();
        println!("PARENT_ONLY|floor={}|nodes={}|exact={exact}|mismatch={}|residual_bytes=0",SIZES[i],hi.len(),hi.len()-exact);
        lo=hi;
    }
}

fn freeze_quant(src:&[u8])->Vec<u8>{
    assert_eq!(&src[..4],b"CFR1");
    assert_eq!(src.len(),12+8*SIZES.iter().sum::<usize>()+WEIGHTS);
    let mut p=12;let mut levels:Vec<Vec<Node>>=SIZES.iter().map(|&n|read_nodes(src,&mut p,n)).collect();
    parent_only(&levels);
    let weights=&src[p..];let mut residuals=Vec::new();
    for i in (1..4).rev(){
        let hi=levels.pop().unwrap();
        let lo=levels.last().unwrap();
        let (delta,equal)=encode_diff(lo,&hi);
        let raw=hi.len()*8;
        let sparse=encode_sparse(lo,&hi);
        assert_eq!(decode_sparse(lo,&sparse,hi.len()),hi);
        let dense_bytes=delta.len();let sparse_bytes=sparse.len();
        let (mode,payload)=if sparse_bytes<raw && sparse_bytes<dense_bytes{(2u8,sparse)}else if dense_bytes<raw{(1u8,delta)}else{
            let mut b=Vec::with_capacity(raw);for &v in &hi{put_node(&mut b,v);} (0,b)
        };
        println!("FROZEN_SIDE_COMPARE|from={}|to={}|raw_bytes={raw}|dense_bytes={dense_bytes}|sparse_bytes={sparse_bytes}|selected={mode}|paid_bytes={}",SIZES[i],SIZES[i-1],payload.len());
        println!("FROZEN_RUNG|from={}|to={}|raw_upper_bytes={raw}|exact_parent_nodes={equal}|nonidentical_nodes={}|residual_bytes={}|mode={mode}|upper_allocation_dropped=YES",SIZES[i],SIZES[i-1],hi.len()-equal,payload.len());
        drop(hi);
        residuals.push((mode,payload));
    }
    let mut out=b"CFQ1".to_vec();out.extend_from_slice(&src[4..12]);
    for &n in &levels[0]{put_node(&mut out,n);}
    out.extend_from_slice(weights);
    for (mode,delta) in residuals.into_iter().rev(){
        out.push(mode);out.extend_from_slice(&(delta.len() as u32).to_le_bytes());out.extend_from_slice(&delta);
    }
    out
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
        let hi=match mode{0=>{assert_eq!(len,n*8);read_nodes(payload,&mut 0usize,n)},1=>decode_diff(&lo,payload,n),2=>decode_sparse(&lo,payload,n),_=>panic!("mode")};
        for &v in &hi{put_node(&mut out,v);}
        println!("FROZEN_PLAY|from={}|to={n}|reconstructed_nodes={n}",lo.len());
        lo=hi;
    }
    assert_eq!(p,src.len());out.extend_from_slice(weights);out
}
fn main(){
    let a:Vec<String>=env::args().collect();
    let src=fs::read(&a[2]).unwrap();
    let out=match a[1].as_str(){"quant"=>freeze_quant(&src),"play"=>play_quant(&src),_=>panic!("mode")};
    fs::write(&a[3],&out).unwrap();
    println!("FROZEN_SIZE|phase={}|input_bytes={}|output_bytes={}",a[1],src.len(),out.len());
}
