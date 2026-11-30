//! FNL1 wire format, streamed in constant memory; compatible with prior contest.
#![forbid(unsafe_code)]
use std::{env,fs::{self,File},io::{self,Read,Write},path::Path};

fn read_u64(r:&mut impl Read)->io::Result<u64>{
    let mut b=[0;8];r.read_exact(&mut b)?;Ok(u64::from_le_bytes(b))
}
fn read_byte(r:&mut impl Read)->io::Result<u8>{
    let mut b=[0];r.read_exact(&mut b)?;Ok(b[0])
}
fn main()->io::Result<()>{
    let a=env::args().collect::<Vec<_>>();
    if a[1]=="pack"{
        let n=a[2].parse::<u64>().expect("length");
        let sha=fs::read(&a[3])?;assert_eq!(sha.len(),32);
        let mode=a[4].as_bytes();assert!(!mode.is_empty()&&mode.len()<256);
        let parts=&a[5..];assert!(!parts.is_empty()&&parts.len()<256);
        let mut out=io::BufWriter::new(io::stdout().lock());
        out.write_all(b"FNL1")?;out.write_all(&n.to_le_bytes())?;
        out.write_all(&sha)?;out.write_all(&[mode.len() as u8])?;
        out.write_all(mode)?;out.write_all(&[parts.len() as u8])?;
        for part in parts{
            let mut f=File::open(part)?;let len=f.metadata()?.len();
            out.write_all(&len.to_le_bytes())?;
            assert_eq!(io::copy(&mut f,&mut out)?,len);
        }
        out.flush()?;
    }else{
        assert_eq!(a[1],"unpack");
        let mut r=io::BufReader::new(File::open(&a[2])?);
        let dir=Path::new(&a[3]);fs::create_dir_all(dir)?;
        let mut magic=[0;4];r.read_exact(&mut magic)?;assert_eq!(&magic,b"FNL1");
        let n=read_u64(&mut r)?;let mut sha=[0;32];r.read_exact(&mut sha)?;
        let m=usize::from(read_byte(&mut r)?);assert!(m>0);
        let mut mode=vec![0;m];r.read_exact(&mut mode)?;
        let count=read_byte(&mut r)?;assert!(count>0);
        for i in 0..count{
            let len=read_u64(&mut r)?;
            let mut f=File::create(dir.join(i.to_string()))?;
            assert_eq!(io::copy(&mut (&mut r).take(len),&mut f)?,len);
        }
        let mut end=[0];assert_eq!(r.read(&mut end)?,0);
        fs::write(dir.join("size"),n.to_string())?;
        fs::write(dir.join("source.sha256"),sha)?;
        fs::write(dir.join("mode"),mode)?;
    }
    Ok(())
}
