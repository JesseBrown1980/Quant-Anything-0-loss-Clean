#![forbid(unsafe_code)]
use std::{env,fs};
include!("brown-center.rs");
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


// Every original bit observation increments one node on every floor. The
// masked addresses make four children partition the parent visits. Saturation
// may break the identity; test it for every parent before omitting any count.
fn conservation(lo:&[Node],hi:&[Node])->usize{
    assert_eq!(hi.len(),lo.len()*4);
    (0..lo.len()).filter(|&i|{
        (0..4).map(|j|u64::from(hi[i+j*lo.len()].n)).sum::<u64>()!=u64::from(lo[i].n)
    }).count()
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
fn encode_conserved(lo:&[Node],hi:&[Node],policy:u8,exact:bool)->Vec<u8>{
    let mut out=Vec::new();
    for (i,&p) in lo.iter().enumerate(){
        let mut remaining=i64::from(p.n);let mut prior=Vec::with_capacity(4);
        for j in 0..4{
            let child=hi[i+j*lo.len()];
            let pred=remaining/(4-j) as i64;
            if !exact||j!=3{varint(&mut out,i64::from(child.n)-pred);}
            else{assert_eq!(i64::from(child.n),pred);}
            varint(&mut out,i64::from(child.offset)-i64::from(predicted_offset(p,&prior,policy)));
            remaining-=i64::from(child.n);prior.push(child);
        }
    }
    out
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
fn self_check(){
    for n in [1usize,4,256]{
        let lo:Vec<_>=(0..n).map(|i|Node{offset:i as i32-100,n:10}).collect();
        let mut hi:Vec<_>=(0..4*n).map(|i|Node{offset:(i as i32).wrapping_mul(79)-1000,n:(i/n+1) as u32}).collect();
        assert_eq!(conservation(&lo,&hi),0);
        for policy in 0..4{let x=encode_conserved(&lo,&hi,policy,true);assert_eq!(decode_conserved(&lo,&x,policy,true),hi);}
        hi[0].n=11;assert_eq!(conservation(&lo,&hi),1);
        for policy in 0..4{let x=encode_conserved(&lo,&hi,policy,false);assert_eq!(decode_conserved(&lo,&x,policy,false),hi);}
    }
    println!("CONSERVATION_CONTROL_PASS|exact_cases=12|nonconserved_cases=12");
}


// Original Brown Ledger center/separations/remainder applied to actual
// Crown child observations and offset corrections. Fourth count is
// regenerated by the independently verified partition identity.
fn put_column(values:[i64;3],out:&mut Vec<u8>){
    let c=CenterColumn::freeze(values);
    put_signed(c.center,out);put_signed(c.negative,out);put_signed(c.positive,out);out.push(c.remainder);
}
fn get_column(b:&[u8],at:&mut usize)->[i64;3]{
    let center=get_signed(b,at).unwrap();let negative=get_signed(b,at).unwrap();let positive=get_signed(b,at).unwrap();
    let remainder=b[*at];*at+=1;
    CenterColumn{center,negative,positive,remainder}.play().unwrap()
}
fn encode_brown(lo:&[Node],hi:&[Node])->Vec<u8>{
    assert_eq!(conservation(lo,hi),0);
    let mut out=Vec::new();
    for (i,&p) in lo.iter().enumerate(){
        let ch=[hi[i],hi[i+lo.len()],hi[i+2*lo.len()],hi[i+3*lo.len()]];
        let base=i64::from(p.n)/4;
        put_column(std::array::from_fn(|j|i64::from(ch[j].n)-base),&mut out);
        put_column(std::array::from_fn(|j|i64::from(ch[j].offset)-i64::from(p.offset)),&mut out);
        put_signed(i128::from(ch[3].offset)-i128::from(p.offset),&mut out);
    }
    out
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

fn freeze_quant(src:&[u8])->Vec<u8>{
    assert_eq!(&src[..4],b"CFR1");
    assert_eq!(src.len(),12+8*SIZES.iter().sum::<usize>()+WEIGHTS);
    let mut p=12;let mut levels:Vec<Vec<Node>>=SIZES.iter().map(|&n|read_nodes(src,&mut p,n)).collect();
    self_check();parent_only(&levels);
    let weights=&src[p..];let mut residuals=Vec::new();
    for i in (1..4).rev(){
        let hi=levels.pop().unwrap();
        let lo=levels.last().unwrap();
        let (delta,equal)=encode_diff(lo,&hi);
        let raw=hi.len()*8;
        let sparse=encode_sparse(lo,&hi);
        assert_eq!(decode_sparse(lo,&sparse,hi.len()),hi);
        let dense_bytes=delta.len();let sparse_bytes=sparse.len();
        let (mut mode,mut payload)=if sparse_bytes<raw && sparse_bytes<dense_bytes{(2u8,sparse)}else if dense_bytes<raw{(1u8,delta)}else{
            let mut b=Vec::with_capacity(raw);for &v in &hi{put_node(&mut b,v);} (0,b)
        };
        let violations=conservation(lo,&hi);
        println!("COUNT_CONSERVATION|from={}|to={}|parent_nodes={}|violations={violations}|omittable_count_fields={}",SIZES[i],SIZES[i-1],lo.len(),if violations==0{lo.len()}else{0});
        for policy in 0..4{
            let exact=violations==0;
            let candidate=encode_conserved(lo,&hi,policy,exact);
            assert_eq!(decode_conserved(lo,&candidate,policy,exact),hi);
            let tag=3+policy+if exact{0}else{4};
            println!("REGEN_CANDIDATE|from={}|to={}|policy={policy}|conserved={exact}|bytes={}|tag={tag}",SIZES[i],SIZES[i-1],candidate.len());
            if candidate.len()<payload.len(){mode=tag;payload=candidate;}
        }
        if violations==0{
            let brown=encode_brown(lo,&hi);
            assert_eq!(decode_brown(lo,&brown),hi);
            println!("BROWN_LEDGER_RUNG|from={}|to={}|brown_paid_bytes={}|prior_best_bytes={}|restore=EXACT",SIZES[i],SIZES[i-1],brown.len(),payload.len());
            if brown.len()<payload.len(){mode=11;payload=brown;}
        }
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
        let hi=match mode{0=>{assert_eq!(len,n*8);read_nodes(payload,&mut 0usize,n)},1=>decode_diff(&lo,payload,n),2=>decode_sparse(&lo,payload,n),3..=10=>decode_conserved(&lo,payload,(mode-3)%4,mode<7),11=>decode_brown(&lo,payload),_=>panic!("mode")};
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
