//! CIPC77: experimental signed residual adapter for the recovered 3/9/27 topology.
#![forbid(unsafe_code)]
#[path="../joined-quant/omega_operator_catalog.rs"]
mod catalog;
use std::{fs,io,path::Path};
const N:usize=132861;
fn bad()->io::Error{io::Error::new(io::ErrorKind::InvalidData,"invalid shadow packet")}
fn need(ok:bool)->io::Result<()>{if ok{Ok(())}else{Err(bad())}}
fn put(out:&mut Vec<u8>,mut n:u64){
    while n>=128{out.push((n as u8)|128);n>>=7;}out.push(n as u8);
}
fn take(b:&[u8],p:&mut usize)->io::Result<u64>{
    let start=*p;let mut n=0;
    for s in (0..64).step_by(7){
        let x=*b.get(*p).ok_or_else(bad)?;*p+=1;
        need(s<63||x<=1)?;
        n|=u64::from(x&127)<<s;
        if x<128{
            let mut canon=Vec::new();put(&mut canon,n);
            need(b[start..*p]==canon)?;return Ok(n);
        }
    }Err(bad())
}
fn slice<'a>(b:&'a[u8],p:&mut usize,n:usize)->io::Result<&'a[u8]>{
    let e=p.checked_add(n).ok_or_else(bad)?;let x=b.get(*p..e).ok_or_else(bad)?;*p=e;Ok(x)
}
fn header(b:&[u8])->io::Result<usize>{
    need(b.len()>=40&&&b[..8]==b"WAVELAW1")?;
    let word=|i|u64::from_le_bytes(b[i..i+8].try_into().expect("header"));
    need(word(8)==2&&word(32)==N as u64)?;
    let mut p=40;take(b,&mut p)?;take(b,&mut p)?;Ok(p)
}
// Sign address: inward(-), present zero, outward(+). Zero is an observed
// residual value, not an absent node. Each sign has three phase children.
fn sign(x:i64)->usize{match x.cmp(&0){std::cmp::Ordering::Less=>0,std::cmp::Ordering::Equal=>1,std::cmp::Ordering::Greater=>2}}
fn zig(x:i64)->u64{((x as u64)<<1)^((x>>63)as u64)}
fn unzig(n:u64)->i64{((n>>1)as i64)^-((n&1)as i64)}
fn pack_tags(tags:&[usize])->Vec<u8>{
    tags.chunks(5).map(|c|c.iter().fold((0u8,1u8),|(v,p),&t|(v+(t as u8)*p,p*3)).0).collect()
}
fn unpack_tags(b:&[u8],n:usize)->io::Result<Vec<usize>>{
    need(b.len()==n.div_ceil(5))?;let mut out=Vec::with_capacity(n);
    for &v in b{let mut t=v;need(t<243)?;for _ in 0..5{if out.len()==n{need(t==0)?;break;}out.push(usize::from(t%3));t/=3;}}
    need(out.len()==n)?;Ok(out)
}
fn freeze_group(packets:[&[u8];2],dir:&Path)->io::Result<()>{
    fs::create_dir_all(dir)?;
    let mut meta=b"SHDW7701".to_vec();
    let mut leaves:[Vec<u8>;9]=std::array::from_fn(|_|Vec::new());
    let mut counts=[0usize;9];
    for packet in packets{
        let mut p=header(packet)?;
        meta.extend((p as u32).to_le_bytes());meta.extend(&packet[..p]);
        let mut tags=Vec::with_capacity(N);
        for i in 0..N{
            let x=unzig(take(packet,&mut p)?);let s=sign(x);let leaf=3*s+i%3;
            tags.push(s);counts[leaf]+=1;
            if x!=0{put(&mut leaves[leaf],x.unsigned_abs());}
        }
        need(p==packet.len())?;meta.extend(pack_tags(&tags));
    }
    fs::write(dir.join("meta"),meta)?;
    for (i,b) in leaves.iter().enumerate(){fs::write(dir.join(format!("leaf-{i}")),b)?;}
    println!("SHADOW77_GROUP|path={}|negative={}|zero={}|positive={}|leaves=9",dir.display(),counts[..3].iter().sum::<usize>(),counts[3..6].iter().sum::<usize>(),counts[6..].iter().sum::<usize>());
    Ok(())
}
fn play_group(dir:&Path)->io::Result<[Vec<u8>;2]>{
    let m=fs::read(dir.join("meta"))?;need(m.starts_with(b"SHDW7701"))?;let mut p=8;
    let mut leaves=Vec::new();for i in 0..9{leaves.push(fs::read(dir.join(format!("leaf-{i}")))?);}
    let mut pos=[0usize;9];let mut out:[Vec<u8>;2]=std::array::from_fn(|_|Vec::new());
    for packet in &mut out{
        let k=u32::from_le_bytes(slice(&m,&mut p,4)?.try_into().map_err(|_|bad())?)as usize;
        need((42..=60).contains(&k))?;
        packet.extend(slice(&m,&mut p,k)?);need(header(packet)?==k)?;
        let tags=unpack_tags(slice(&m,&mut p,N.div_ceil(5))?,N)?;
        for (i,s) in tags.into_iter().enumerate(){
            let leaf=3*s+i%3;
            let x=if s==1{0}else{
                let a=take(&leaves[leaf],&mut pos[leaf])?;need(a>0)?;
                if s==0{if a==1u64<<63{i64::MIN}else{-i64::try_from(a).map_err(|_|bad())?}}
                else{i64::try_from(a).map_err(|_|bad())?}
            };
            put(packet,zig(x));
        }
    }
    need(p==m.len()&&pos.iter().zip(&leaves).all(|(&p,b)|p==b.len()))?;
    Ok(out)
}
fn main()->io::Result<()>{
    let a:Vec<String>=std::env::args().collect();
    need(a.len()==4)?;
    let input=Path::new(&a[2]);let output=Path::new(&a[3]);
    match a[1].as_str(){
        "freeze"=>{
            fs::create_dir_all(output)?;
            let mut checks=0;
            for group in 0..3{
                let x=fs::read(input.join(format!("original-{}.law",2*group)))?;
                let y=fs::read(input.join(format!("original-{}.law",2*group+1)))?;
                for packet in [&x,&y]{
                    for op in catalog::OPERATORS{
                        let v=catalog::apply_operator(op.id,packet).map_err(|_|bad())?;
                        need(catalog::invert_operator(op.id,&v).map_err(|_|bad())?==*packet)?;checks+=1;
                    }
                }
                let dir=output.join(format!("group-{group}"));freeze_group([&x,&y],&dir)?;
                need(play_group(&dir)?==[x,y])?;
            }
            let mut r=[0,1,2];for _ in 0..3{r.rotate_left(1);}need(r==[0,1,2])?;
            println!("SHADOW77_FREEZE|groups=3|shadows=9|leaves=27|catalog_inverse_checks={checks}|r3=1|scope=wave_residual_adapter");
        },
        "play"=>{
            fs::create_dir_all(output)?;
            for group in 0..3{
                let packets=play_group(&input.join(format!("group-{group}")))?;
                for (i,p) in packets.iter().enumerate(){fs::write(output.join(format!("original-{}.law",2*group+i)),p)?;}
            }
        },
        _=>return Err(bad()),
    }Ok(())
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]fn signs_and_tags(){
        let xs=[i64::MIN,-7,-1,0,1,7,i64::MAX];for x in xs{assert_eq!(unzig(zig(x)),x);let mut b=Vec::new();put(&mut b,zig(x));assert_eq!(take(&b,&mut 0).unwrap(),zig(x));}
        let ts=[0,1,2,2,0,1,2];assert_eq!(unpack_tags(&pack_tags(&ts),ts.len()).unwrap(),ts);
        assert!(unpack_tags(&[243],5).is_err());assert!(take(&[128,0],&mut 0).is_err());
    }
}
