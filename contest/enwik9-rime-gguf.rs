#![forbid(unsafe_code)]
// Exact byte-coordinate GGUF and bounded Rime record freeze/play.
// Unlike a voxel census, ordered byte data is carried losslessly.
use std::{collections::HashMap,env,fs,io::{Read,Write,BufReader,BufWriter}};
const CHUNK:usize=81*65536;
fn u32w(w:&mut impl Write,n:u32){w.write_all(&n.to_le_bytes()).unwrap();}
fn u64w(w:&mut impl Write,n:u64){w.write_all(&n.to_le_bytes()).unwrap();}
fn u32r(r:&mut impl Read)->usize{let mut b=[0;4];r.read_exact(&mut b).unwrap();u32::from_le_bytes(b) as usize}
fn u64r(r:&mut impl Read)->u64{let mut b=[0;8];r.read_exact(&mut b).unwrap();u64::from_le_bytes(b)}
fn strw(w:&mut impl Write,s:&str){u64w(w,s.len() as u64);w.write_all(s.as_bytes()).unwrap();}
fn header(n:u64)->Vec<u8>{
    let mut h=Vec::new();
    h.extend_from_slice(b"GGUF");u32w(&mut h,3);u64w(&mut h,1);u64w(&mut h,3);
    strw(&mut h,"general.architecture");u32w(&mut h,8);strw(&mut h,"asolaria-rime-byte-tensor");
    strw(&mut h,"asolaria.source_bytes");u32w(&mut h,10);u64w(&mut h,n);
    strw(&mut h,"asolaria.slice_width");u32w(&mut h,4);u32w(&mut h,27);
    strw(&mut h,"rime.source");u32w(&mut h,2);u64w(&mut h,27);u64w(&mut h,n.div_ceil(27));
    u32w(&mut h,24);u64w(&mut h,0); // GGML_TYPE_I8
    h.resize((h.len()+31)&!31,0);h
}
fn open_r(p:&str)->BufReader<fs::File>{BufReader::new(fs::File::open(p).unwrap())}
fn open_w(p:&str)->BufWriter<fs::File>{BufWriter::new(fs::File::create(p).unwrap())}
fn end(r:&mut impl Read){let mut b=[0;1];assert_eq!(r.read(&mut b).unwrap(),0);}
fn var(out:&mut Vec<u8>,mut x:usize){while x>=128{out.push((x as u8&127)|128);x>>=7;}out.push(x as u8);}
fn read_var(b:&[u8],at:&mut usize)->usize{
    let mut x=0;for shift in (0..35).step_by(7){let q=b[*at];*at+=1;x|=usize::from(q&127)<<shift;if q<128{return x;}}panic!("varint");
}
// Repeated exact records reference an earlier record in this bounded room.
// Zero token denotes literal; positive token is backward distance.
fn freeze_block(b:&[u8],width:usize)->Vec<u8>{
    let mut seen:HashMap<&[u8],usize>=HashMap::new();let mut out=Vec::new();
    for (i,s) in b.chunks_exact(width).enumerate(){
        if let Some(prev)=seen.insert(s,i){var(&mut out,i-prev);}
        else{out.push(0);out.extend_from_slice(s);}
    }
    out.extend_from_slice(&b[b.len()/width*width..]);out
}
fn play_block(b:&[u8],n:usize,width:usize)->Vec<u8>{
    let mut out=Vec::with_capacity(n);let mut at=0;
    for i in 0..n/width{
        let d=read_var(b,&mut at);
        if d==0{out.extend_from_slice(&b[at..at+width]);at+=width;}
        else{assert!(d<=i);let p=(i-d)*width;out.extend_from_within(p..p+width);}
    }
    out.extend_from_slice(&b[at..]);assert_eq!(out.len(),n);out
}
fn gguf(src:&str,dst:&str,n:u64){
    let mut r=open_r(src);let mut w=open_w(dst);w.write_all(&header(n)).unwrap();
    assert_eq!(std::io::copy(&mut r,&mut w).unwrap(),n);
    w.write_all(&[0;27][..(n.div_ceil(27)*27-n) as usize]).unwrap();w.flush().unwrap();
}
fn freeze(src:&str,dst:&str,n:u64){
    let mut r=open_r(src);let mut w=open_w(dst);
    let h=header(n);let mut actual=vec![0;h.len()];r.read_exact(&mut actual).unwrap();assert_eq!(h,actual);
    w.write_all(b"RPF1").unwrap();u64w(&mut w,n);
    let mut left=n;let mut totals=[0u64;4];let mut paid=12u64;
    while left>0{
        let m=left.min(CHUNK as u64) as usize;let mut raw=vec![0;m];r.read_exact(&mut raw).unwrap();
        let mut mode=0u8;let mut best=raw.clone();
        for (tag,width) in [(1,9),(2,27),(3,81)]{
            let c=freeze_block(&raw,width);
            if c.len()<best.len(){assert_eq!(play_block(&c,m,width),raw);mode=tag;best=c;}
        }
        w.write_all(&[mode]).unwrap();u32w(&mut w,best.len() as u32);w.write_all(&best).unwrap();
        paid+=5+best.len() as u64;totals[usize::from(mode)]+=1;left-=m as u64;
    }
    let mut pad=vec![0;(n.div_ceil(27)*27-n) as usize];r.read_exact(&mut pad).unwrap();assert!(pad.iter().all(|x|*x==0));end(&mut r);w.flush().unwrap();
    println!("RIME_FREEZE|source_bytes={n}|frozen_bytes={paid}|raw_rooms={}|width9_rooms={}|width27_rooms={}|width81_rooms={}|max_live_source_bytes={CHUNK}",totals[0],totals[1],totals[2],totals[3]);
}
fn play(src:&str,gg:&str,body:&str,n:u64){
    let mut r=open_r(src);let mut h=[0;4];r.read_exact(&mut h).unwrap();assert_eq!(&h,b"RPF1");assert_eq!(u64r(&mut r),n);
    let mut g=open_w(gg);let mut w=open_w(body);g.write_all(&header(n)).unwrap();
    let mut left=n;let mut count=0;
    while left>0{
        let m=left.min(CHUNK as u64) as usize;let mut tag=[0];r.read_exact(&mut tag).unwrap();
        let len=u32r(&mut r);assert!(len<=m);let mut b=vec![0;len];r.read_exact(&mut b).unwrap();
        let raw=match tag[0]{0=>{assert_eq!(len,m);b},1=>play_block(&b,m,9),2=>play_block(&b,m,27),3=>play_block(&b,m,81),_=>panic!("tag")};
        w.write_all(&raw).unwrap();g.write_all(&raw).unwrap();left-=m as u64;count+=1;
    }
    end(&mut r);g.write_all(&[0;27][..(n.div_ceil(27)*27-n) as usize]).unwrap();g.flush().unwrap();w.flush().unwrap();
    println!("RIME_PLAY|source_bytes={n}|rooms_played={count}|temporary_rooms_retained=0");
}
fn main(){
    let a:Vec<String>=env::args().collect();
    match a[1].as_str(){
        "gguf"=>{assert_eq!(a.len(),5);gguf(&a[2],&a[3],a[4].parse().unwrap());}
        "freeze"=>{assert_eq!(a.len(),5);freeze(&a[2],&a[3],a[4].parse().unwrap());}
        "play"=>{assert_eq!(a.len(),6);play(&a[2],&a[3],&a[4],a[5].parse().unwrap());}
        "check"=>{for width in [9,27,81]{let mut b=vec![42;width*7];b.extend_from_slice(b"tail");assert_eq!(play_block(&freeze_block(&b,width),b.len(),width),b);}println!("RIME_CONTROL_PASS|widths=3");}
        _=>panic!("command")
    }
}
