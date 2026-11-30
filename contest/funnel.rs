// FNL1: selected original archive components plus exact source size.
// Candidate costs include every length, all payload components and source SHA256.
use std::{env,fs,path::Path};
fn u64at(b:&[u8],p:&mut usize)->usize{
    let end=p.checked_add(8).unwrap();
    let v=u64::from_le_bytes(b[*p..end].try_into().unwrap());
    *p=end;usize::try_from(v).unwrap()
}
fn main(){
    let a=env::args().collect::<Vec<_>>();
    if a[1]=="pack" {
        let n=a[2].parse::<u64>().unwrap();
        let sha=fs::read(&a[3]).unwrap();
        assert_eq!(sha.len(),32);
        let mut best:Option<(String,Vec<u8>)>=None;
        for spec in &a[5..]{
            let fields=spec.split(':').collect::<Vec<_>>();
            let mode=fields[0].as_bytes();
            assert!(!mode.is_empty()&&mode.len()<256&&fields.len()>1&&fields.len()<256);
            let mut out=b"FNL1".to_vec();
            out.extend(n.to_le_bytes());out.extend(&sha);
            out.push(mode.len() as u8);out.extend(mode);
            out.push((fields.len()-1) as u8);
            for path in &fields[1..]{
                let b=fs::read(path).unwrap();out.extend((b.len() as u64).to_le_bytes());out.extend(b);
            }
            if best.as_ref().map_or(true,|(_,b)|out.len()<b.len()){best=Some((fields[0].to_owned(),out));}
        }
        let (mode,out)=best.unwrap();fs::write(&a[4],&out).unwrap();
        println!("FUNNEL|selected={mode}|archive_bytes={}|original_bytes={n}",out.len());
    }else{
        let b=fs::read(&a[2]).unwrap();assert!(b.starts_with(b"FNL1"));let mut p=4;
        let n=u64at(&b,&mut p);let dir=Path::new(&a[3]);fs::create_dir_all(dir).unwrap();
        fs::write(dir.join("source.sha256"),&b[p..p+32]).unwrap();p+=32;
        let m=b[p] as usize;p+=1;
        let mode=std::str::from_utf8(&b[p..p+m]).unwrap();p+=m;
        let count=b[p] as usize;p+=1;
        for i in 0..count{
            let len=u64at(&b,&mut p);let end=p.checked_add(len).unwrap();
            fs::write(dir.join(i.to_string()),&b[p..end]).unwrap();p=end;
        }
        assert_eq!(p,b.len());fs::write(dir.join("size"),n.to_string()).unwrap();
        fs::write(dir.join("mode"),mode).unwrap();
    }
}
