#![forbid(unsafe_code)]
// Integer-only bootstrap codec. Each independent part is raw or an LZ
// token stream, whichever is smaller. No external dictionary or model.
use std::{env,fs,io::{Read,Write},path::Path};
fn key(b:&[u8],i:usize)->usize{
    ((usize::from(b[i])*251+usize::from(b[i+1]))*251+usize::from(b[i+2]))&65535
}
fn literals(b:&[u8],out:&mut Vec<u8>){
    for chunk in b.chunks(128){out.push((chunk.len()-1) as u8);out.extend_from_slice(chunk);}
}
fn encode(b:&[u8])->Vec<u8>{
    let mut table=vec![usize::MAX;65536];
    let mut out=Vec::new();let (mut i,mut start)=(0,0);
    while i+3<=b.len(){
        let h=key(b,i);let prev=table[h];table[h]=i;
        let mut n=0;
        if prev!=usize::MAX&&i-prev<=65535{
            let max=(b.len()-i).min(130);
            while n<max&&b[prev+n]==b[i+n]{n+=1;}
        }
        if n>=3{
            literals(&b[start..i],&mut out);
            out.push(128|((n-3) as u8));
            out.extend_from_slice(&((i-prev) as u16).to_le_bytes());
            for j in i+1..i+n{if j+3<=b.len(){table[key(b,j)]=j;}}
            i+=n;start=i;
        }else{i+=1;}
    }
    literals(&b[start..],&mut out);out
}
fn decode(b:&[u8],n:usize)->Vec<u8>{
    let mut out=Vec::with_capacity(n);let mut i=0;
    while i<b.len(){
        let token=b[i];i+=1;
        if token<128{
            let count=usize::from(token)+1;
            assert!(count<=n-out.len());
            out.extend_from_slice(&b[i..i+count]);i+=count;
        }else{
            let count=usize::from(token&127)+3;
            let dist=usize::from(u16::from_le_bytes(b[i..i+2].try_into().unwrap()));i+=2;
            assert!(dist!=0&&dist<=out.len()&&count<=n-out.len());
            for _ in 0..count{out.push(out[out.len()-dist]);}
        }
    }
    assert_eq!(out.len(),n);out
}
fn size(r:&mut impl Read)->usize{let mut v=[0;8];r.read_exact(&mut v).unwrap();usize::try_from(u64::from_le_bytes(v)).unwrap()}
fn check(){
    for b in [Vec::new(),vec![7],vec![7;10000],(0..65537u32).map(|i|i.wrapping_mul(2654435761) as u8).collect(),(0..10000).map(|i|(i%17) as u8).collect()]{
        assert_eq!(decode(&encode(&b),b.len()),b);
    }
    println!("BOOTSTRAP_CONTROL_PASS|cases=5");
}
fn main(){
    let a:Vec<String>=env::args().collect();
    if a[1]=="check"{check();return;}
    let files=&a[3..];
    assert!(!files.is_empty()&&files.len()<=255);
    if a[1]=="pack"{
        let mut w=std::io::BufWriter::new(fs::File::create(&a[2]).unwrap());
        w.write_all(b"BLZ1").unwrap();w.write_all(&[files.len() as u8]).unwrap();
        for (i,path) in files.iter().enumerate(){
            let raw=fs::read(path).unwrap();let z=encode(&raw);
            let (tag,body)=if z.len()<raw.len(){(1u8,&z)}else{(0u8,&raw)};
            w.write_all(&[tag]).unwrap();w.write_all(&(raw.len() as u64).to_le_bytes()).unwrap();
            w.write_all(&(body.len() as u64).to_le_bytes()).unwrap();w.write_all(body).unwrap();
            println!("BOOTSTRAP_PART|index={i}|raw_bytes={}|lz_bytes={}|paid_bytes={}|mode={tag}",raw.len(),z.len(),body.len()+17);
        }
        w.flush().unwrap();
    }else{
        assert_eq!(a[1],"unpack");
        let mut r=std::io::BufReader::new(fs::File::open(&a[2]).unwrap());let mut h=[0;5];r.read_exact(&mut h).unwrap();
        assert_eq!(&h[..4],b"BLZ1");assert_eq!(usize::from(h[4]),files.len());
        for path in files{
            let mut tag=[0];r.read_exact(&mut tag).unwrap();let n=size(&mut r);let m=size(&mut r);
            assert!(n<=200_000_000&&m<=n);
            let mut b=vec![0;m];r.read_exact(&mut b).unwrap();
            let out=match tag[0]{0=>{assert_eq!(m,n);b},1=>decode(&b,n),_=>panic!("tag")};
            if let Some(p)=Path::new(path).parent(){if !p.as_os_str().is_empty(){fs::create_dir_all(p).unwrap();}}
            fs::write(path,out).unwrap();
        }
        let mut tail=[0];assert_eq!(r.read(&mut tail).unwrap(),0);
    }
}
