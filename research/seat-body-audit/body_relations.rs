#![forbid(unsafe_code)]
// Adapter to the accepted CIPC79 frozen wire grammar (lag two, no updates).
// Only earlier reconstructed streams may be referenced. All candidates are charged.
use std::{fs,io::{self,Read,Write},path::{Path,PathBuf},process::Command};
const STREAMS:usize=18;
const COUNT:usize=132_863;
fn bad()->io::Error{io::Error::new(io::ErrorKind::InvalidData,"body relation invariant")}
fn need(ok:bool)->io::Result<()>{if ok{Ok(())}else{Err(bad())}}
fn put(out:&mut Vec<u8>,x:i64){
    let mut n=((x as u64)<<1)^((x>>63) as u64);
    while n>=128{out.push((n as u8)|128);n>>=7;}out.push(n as u8);
}
fn get(b:&[u8],p:&mut usize)->io::Result<i64>{
    let start=*p;let mut n=0u64;
    for s in (0..64).step_by(7){
        let x=*b.get(*p).ok_or_else(bad)?;*p+=1;need(s<63||x<=1)?;
        n|=u64::from(x&127)<<s;
        if x<128{
            let v=((n>>1)as i64)^-((n&1)as i64);
            let mut check=Vec::new();put(&mut check,v);need(b[start..*p]==check)?;return Ok(v)
        }
    }Err(bad())
}
fn values(b:&[u8])->io::Result<Vec<i64>>{
    need(b.first()==Some(&0))?;
    let mut p=1;let mut v=Vec::with_capacity(COUNT);
    for _ in 0..COUNT{v.push(get(b,&mut p)?);}need(p==b.len())?;Ok(v)
}
fn original(v:&[i64])->Vec<u8>{let mut b=vec![0];for &x in v{put(&mut b,x);}b}
fn file(root:&Path,i:usize)->PathBuf{root.join(format!("g{}-c{}.wire",i/6,i%6))}
fn cost(b:&[u8],scratch:&Path)->io::Result<usize>{
    fs::write(scratch,b)?;
    let o=Command::new("xz").args(["-3","-c","--"]).arg(scratch).output()?;
    need(o.status.success())?;Ok(o.stdout.len())
}
fn packet(v:&[i64],prior:&[i64],sign:i64,reference:usize)->io::Result<Vec<u8>>{
    need(v.len()==prior.len())?;
    let mut b=vec![if sign==1{2}else{3},reference as u8];
    for (&x,&y) in v.iter().zip(prior){put(&mut b,x.checked_sub(y.checked_mul(sign).ok_or_else(bad)?).ok_or_else(bad)?);}
    Ok(b)
}
fn freeze(root:&Path,out:&Path)->io::Result<()>{
    let scratch=out.with_extension("scratch");let mut histories:Vec<Vec<i64>>=Vec::new();
    let mut dst=fs::File::create(out)?;dst.write_all(b"BODYREL1")?;
    for i in 0..STREAMS{
        let bytes=fs::read(file(root,i))?;let v=values(&bytes)?;need(original(&v)==bytes)?;
        let mut best=bytes;let mut best_cost=cost(&best,&scratch)?;
        let direct_cost=best_cost;
        for (j,p) in histories.iter().enumerate(){
            if &v==p{best=vec![1,j as u8];break;}
            if best.len()==2{break;}
            // Cross-generation same channel and same-generation sibling channels.
            if j%6!=i%6 && j/6!=i/6{continue;}
            for sign in [1,-1]{
                let candidate=packet(&v,p,sign,j)?;
                let c=cost(&candidate,&scratch)?;
                if c<best_cost{best=candidate;best_cost=c;}
            }
        }
        dst.write_all(&(best.len() as u32).to_le_bytes())?;dst.write_all(&best)?;
        println!("BODY_REL|stream={i}|mode={}|reference={}|direct_xz3={direct_cost}|selected_packet={}",best[0],if best[0]==0{255}else{best[1]},best.len());
        histories.push(v);
    }
    fs::remove_file(scratch)?;Ok(())
}
fn play(input:&Path,root:&Path)->io::Result<()>{
    let mut f=fs::File::open(input)?;let mut magic=[0;8];f.read_exact(&mut magic)?;need(&magic==b"BODYREL1")?;
    fs::create_dir_all(root)?;let mut histories:Vec<Vec<i64>>=Vec::new();
    for i in 0..STREAMS{
        let mut len=[0;4];f.read_exact(&mut len)?;let n=u32::from_le_bytes(len)as usize;need((1..=COUNT*10+2).contains(&n))?;
        let mut b=vec![0;n];f.read_exact(&mut b)?;
        let v=match b[0]{
            0=>values(&b)?,
            1=>{need(n==2&&usize::from(b[1])<i)?;histories[usize::from(b[1])].clone()},
            2|3=>{
                need(n>=2&&usize::from(b[1])<i)?;let sign=if b[0]==2{1}else{-1};
                let prior=&histories[usize::from(b[1])];let mut p=2;let mut v=Vec::with_capacity(COUNT);
                for &y in prior{v.push(get(&b,&mut p)?.checked_add(y.checked_mul(sign).ok_or_else(bad)?).ok_or_else(bad)?);}
                need(p==n)?;v
            },
            _=>return Err(bad())
        };
        fs::write(file(root,i),original(&v))?;histories.push(v);
    }
    need(f.read(&mut [0;1])?==0)
}
fn main()->io::Result<()>{
    let a:Vec<String>=std::env::args().collect();need(a.len()==4)?;
    match a[1].as_str(){"freeze"=>freeze(Path::new(&a[2]),Path::new(&a[3])),"play"=>play(Path::new(&a[2]),Path::new(&a[3])),_=>Err(bad())}
}
