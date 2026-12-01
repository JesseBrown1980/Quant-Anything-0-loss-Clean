#![forbid(unsafe_code)]
// Joined gate: original Quant8 formulas on integer byte windows; original Omega
// and Path2 sources unchanged. Context choice/framing is a NEW integration.
// No neural-inference claim, no standalone claim for a Quant8 descriptor.
#[allow(dead_code)]
mod path2;
#[allow(dead_code)]
mod omega_operator_catalog;

use std::io::{self, Read, Write};
use std::collections::VecDeque;
use path2::{TwoShadow, Shadows, sha256};
use omega_operator_catalog::{apply_operator, invert_operator};
const W:usize=65520; // divisible by 6, 12, 20; exact JS integer index multiplication
const D:usize=1024;
const MAGIC:&[u8;8]=b"JQ8CRT01";
#[derive(Clone)]
struct Q { q:[i8;D], signs:[u8;128], z:[u8;D], t:[i8;D], c:[u8;D], hist:[u16;256], vm:u32, scale:u64 }
fn prime(n:usize)->bool { n>=2 && (2..=n).take_while(|p|p*p<=n).all(|p|n%p!=0) }
fn ppower()->[u8;D] {
    let mut table=[0;D];
    for p in (2..D).filter(|&p|prime(p)) {
        let mut v=p;let mut k=1;
        while v<D {table[v]=if k==1{1}else if k<=3{k+1}else{5};k+=1;v*=p;}
    }
    table
}
fn quant(b:&[u8],pp:&[u8;D])->Q {
    let mut p=[0i64;D];
    for (i,&x) in b.iter().enumerate(){
        let h=(i as u64*2_654_435_761) as u32;
        let v=i64::from(x);p[(h&1023) as usize]+=if h&0x80000000!=0{-v}else{v};
    }
    let m=p.iter().map(|x|x.unsigned_abs()).max().unwrap_or(0);
    let d=m.max(1) as i64;
    let mut o=Q{q:[0;D],signs:[0;128],z:[0;D],t:[0;D],c:[0;D],hist:[0;256],vm:0,scale:m};
    for (j,&v) in p.iter().enumerate(){
        // Exact rational Math.round (ties toward +infinity), not a claim of IEEE binary64 parity.
        let q=(254*v+d).div_euclid(2*d) as i8;
        o.q[j]=q;
        if v<0{o.signs[j/8]|=1<<(j%8);}
        let a=v.unsigned_abs();
        let mut z=0u8;
        if a==0{z=15;}else{while z<15 && (a<<(z+1))<=m{z+=1;}}
        o.z[j]=z;
        o.t[j]=if 100*v>33*d{1}else if 100*v< -33*d{-1}else{0};
        o.c[j]=if 2*v>d{3}else if v>0{2}else if 2*v> -d{1}else{0};
        o.hist[(i16::from(q)+128) as usize]+=1;
        if q!=0{o.vm+=u32::from(pp[j]);}
    }
    o
}
impl Q {
    fn digest(&self)->[u8;32]{
        let mut b=Vec::with_capacity(5300);
        b.extend(self.q.iter().map(|&x|x as u8));b.extend(self.signs);b.extend(self.z);
        b.extend(self.t.iter().map(|&x|x as u8));b.extend(self.c);
        for x in self.hist{b.extend(u32::from(x).to_le_bytes());}
        b.extend(self.vm.to_le_bytes());b.extend(self.scale.to_le_bytes());
        sha256(&b).0
    }
    fn distance(&self,o:&Self)->u64{
        let mut n=0u64;
        for j in 0..D {
            n+=u64::from(self.q[j].abs_diff(o.q[j]))+u64::from(self.z[j].abs_diff(o.z[j]))
                +u64::from(self.t[j].abs_diff(o.t[j]))+u64::from(self.c[j].abs_diff(o.c[j]));
        }
        for j in 0..128{n+=u64::from((self.signs[j]^o.signs[j]).count_ones());}
        for j in 0..256{n+=u64::from(self.hist[j].abs_diff(o.hist[j]));}
        n+u64::from(self.vm.abs_diff(o.vm))+u64::from(self.scale.leading_zeros().abs_diff(o.scale.leading_zeros()))
    }
}
fn read_block(r:&mut impl Read,b:&mut[u8])->io::Result<usize>{
    let mut n=0;while n<b.len(){let k=r.read(&mut b[n..])?;if k==0{break;}n+=k;}Ok(n)
}
fn bad()->io::Error{io::Error::new(io::ErrorKind::InvalidData,"joined quant validation")}
fn run_count(x:&[u8])->usize{x.windows(2).filter(|w|w[0]!=w[1]).count()}
fn choose_operator(x:&[u8])->u8{
    let sample=&x[..x.len().min(240)];
    (0..40u8).min_by_key(|&i| (run_count(&apply_operator(i,sample).expect("original operator")),i)).unwrap_or(0)
}
// Each original two-shadow residue fits 26+25 bits; zero block elision is a new,
// fully charged frame. No source bytes or predictor hidden in the CRT representation.
fn shadow_frame(codec:&TwoShadow,b:&[u8])->io::Result<Vec<u8>>{
    let s=codec.project(b);
    if codec.recover(&s).map_err(|_|bad())?!=b{return Err(bad());}
    let n=s.shadow_a.len();let flags=n.div_ceil(8);
    let mut out=vec![0u8;flags];
    for i in 0..n{
        let a=s.shadow_a[i];let c=s.shadow_b[i];
        if a!=0||c!=0{out[i/8]|=1<<(i%8);let v=a|(c<<26);out.extend(&v.to_le_bytes()[..7]);}
    }
    Ok(out)
}
fn unshadow(codec:&TwoShadow,b:&[u8],len:usize)->io::Result<Vec<u8>>{
    let n=len.div_ceil(6);let flags=n.div_ceil(8);
    if b.len()<flags{return Err(bad());}
    let mut pos=flags;let mut s=Shadows{shadow_a:Vec::with_capacity(n),shadow_b:Vec::with_capacity(n),orig_len:len};
    for i in 0..n{
        let (a,c)=if b[i/8]&(1<<(i%8))==0{(0,0)}else{
            if b.len()-pos<7{return Err(bad());}
            let mut z=[0u8;8];z[..7].copy_from_slice(&b[pos..pos+7]);pos+=7;
            let v=u64::from_le_bytes(z);(v&((1<<26)-1),v>>26)
        };
        if a>=codec.p1||c>=codec.p2{return Err(bad());}
        s.shadow_a.push(a);s.shadow_b.push(c);
    }
    if pos!=b.len(){return Err(bad());}
    let x=codec.recover(&s).map_err(|_|bad())?;
    // Reproject to reject noncanonical padding, extra residues, and unused flag bits.
    if shadow_frame(codec,&x)?!=b{return Err(bad());}
    Ok(x)
}
fn encode(mut input:impl Read, mut out:impl Write)->io::Result<()> {
    let pp=ppower();let codec=TwoShadow::new();
    let mut bank:VecDeque<(Vec<u8>,Q)>=VecDeque::new();
    let mut buf=vec![0u8;W];let (mut total,mut frames,mut learned,mut omega,mut shadows,mut charged)=(0u64,0u64,0u64,0u64,0u64,8u64);
    out.write_all(MAGIC)?;
    loop{
        let n=read_block(&mut input,&mut buf)?;if n==0{break;}
        let b=&buf[..n];let q=quant(b,&pp);
        let best=bank.iter().enumerate().filter(|(_,p)|p.0.len()==n).min_by_key(|(i,p)|(q.distance(&p.1),*i));
        let mut idx=0u8;let mut residual=b.to_vec();
        if let Some((i,p))=best {
            let matches=b.iter().zip(&p.0).step_by(16).filter(|(a,c)|a==c).count();
            let zeros=b.iter().step_by(16).filter(|&&a|a==0).count();
            if matches>zeros+n/1024 {
                idx=(i+1) as u8;for (v,c) in residual.iter_mut().zip(&p.0){*v^=*c;}
                learned+=1;
            }
        }
        let op=choose_operator(&residual);let transformed=apply_operator(op,&residual).map_err(|_|bad())?;
        if invert_operator(op,&transformed).map_err(|_|bad())?!=residual{return Err(bad());}
        omega+=u64::from(op!=0);
        let crt=shadow_frame(&codec,&transformed)?;
        let (mode,payload)=if crt.len()<transformed.len(){shadows+=1;(1u8,crt)}else{(0u8,transformed)};
        // frame: n, context ID, original operator ID, shadow mode, extent, source SHA, all-view digest, payload.
        out.write_all(&(n as u32).to_le_bytes())?;out.write_all(&[idx,op,mode])?;
        out.write_all(&(payload.len() as u32).to_le_bytes())?;
        out.write_all(&sha256(b).0)?;out.write_all(&q.digest())?;out.write_all(&payload)?;
        charged+=75+payload.len() as u64;total+=n as u64;frames+=1;
        bank.push_front((b.to_vec(),q));if bank.len()>4{bank.pop_back();}
    }
    out.flush()?;
    eprintln!("JOINED_ENCODE|source_bytes={total}|frames={frames}|context_selected={learned}|omega_nonidentity={omega}|crt_selected={shadows}|crt_candidates_verified={frames}|framed_bytes={charged}|observations=8|gnn=NOT_RUN");
    Ok(())
}
fn decode(mut input:impl Read,mut out:impl Write)->io::Result<()>{
    let pp=ppower();let codec=TwoShadow::new();let mut bank:VecDeque<Vec<u8>>=VecDeque::new();
    let mut magic=[0u8;8];input.read_exact(&mut magic)?;if &magic!=MAGIC{return Err(bad());}
    let mut total=0u64;let mut frames=0u64;
    loop{
        let mut head=[0u8;75];let n=read_block(&mut input,&mut head)?;if n==0{break;}if n!=75{return Err(bad());}
        let len=u32::from_le_bytes(head[..4].try_into().map_err(|_|bad())?) as usize;
        let (id,op,mode)=(head[4],head[5],head[6]);
        let extent=u32::from_le_bytes(head[7..11].try_into().map_err(|_|bad())?) as usize;
        if len==0||len>W||extent>len||mode>1||id>4||op>=40{return Err(bad());}
        let mut b=vec![0;extent];input.read_exact(&mut b)?;
        if mode==1{b=unshadow(&codec,&b,len)?;}else if b.len()!=len{return Err(bad());}
        let mut raw=invert_operator(op,&b).map_err(|_|bad())?;
        if id!=0{
            let p=bank.get(usize::from(id-1)).ok_or_else(bad)?;if p.len()!=len{return Err(bad());}
            for (v,c) in raw.iter_mut().zip(p){*v^=*c;}
        }
        if raw.len()!=len||sha256(&raw).0!=head[11..43]||quant(&raw,&pp).digest()!=head[43..75]{return Err(bad());}
        out.write_all(&raw)?;total+=len as u64;frames+=1;
        bank.push_front(raw);if bank.len()>4{bank.pop_back();}
    }
    out.flush()?;eprintln!("JOINED_DECODE|restored_bytes={total}|frames={frames}|sha_and_quant_reprojection=PASS");Ok(())
}
fn main()->io::Result<()>{
    let mode=std::env::args().nth(1).ok_or_else(bad)?;
    let i=io::stdin().lock();let o=io::stdout().lock();
    match mode.as_str(){"encode"=>encode(i,o),"decode"=>decode(i,o),_=>Err(bad())}
}
