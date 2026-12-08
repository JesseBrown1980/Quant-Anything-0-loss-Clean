#![forbid(unsafe_code)]
use std::{fs,io};
const SCALE:i128=1024;
#[derive(Clone,Copy,Debug)]
struct Law { lag:usize, slope:i64, offset:i64 }
fn prediction(l:Law,x:i64)->i64 { ((i128::from(l.slope)*i128::from(x)+i128::from(l.offset))/SCALE) as i64 }
fn mae(v:&[i64],l:Law,start:usize,end:usize)->u128 {
    (start..end).map(|i|u128::from((v[i]-prediction(l,v[i-l.lag])).unsigned_abs())).sum()
}
fn put(out:&mut Vec<u8>,x:i64) {
    let mut n=((x as u64)<<1)^((x>>63) as u64);
    while n>=128 {out.push((n as u8)|128);n>>=7;}out.push(n as u8);
}
fn take(b:&[u8],i:&mut usize)->i64 {
    let mut n=0u64;
    for s in (0..64).step_by(7) {let x=b[*i];*i+=1;n|=u64::from(x&127)<<s;if x<128 {return ((n>>1) as i64)^-((n&1) as i64);}}
    panic!("invalid varint")
}
fn pack(v:&[i64],l:Law,start:usize)->Vec<u8> {
    let mut b=b"WAVELAW1".to_vec();
    for x in [l.lag as u64,l.slope as u64,l.offset as u64,(v.len()-start) as u64] {b.extend(x.to_le_bytes());}
    for &x in &v[start-l.lag..start] {put(&mut b,x);}
    for i in start..v.len() {put(&mut b,v[i]-prediction(l,v[i-l.lag]));}
    b
}
fn unpack(b:&[u8])->Vec<i64>{
    assert_eq!(&b[..8],b"WAVELAW1");
    let get=|i:usize|u64::from_le_bytes(b[i..i+8].try_into().unwrap());
    let l=Law{lag:get(8) as usize,slope:get(16) as i64,offset:get(24) as i64};
    let n=get(32) as usize;assert!(l.lag>0&&l.lag<=6561&&n<=531441);
    let mut i=40;let mut v=Vec::with_capacity(l.lag+n);
    for _ in 0..l.lag{v.push(take(b,&mut i));}
    for j in l.lag..l.lag+n {v.push(prediction(l,v[j-l.lag])+take(b,&mut i));}
    assert_eq!(i,b.len());v.split_off(l.lag)
}
fn raw(v:&[i64])->Vec<u8>{v.iter().flat_map(|x|x.to_le_bytes()).collect()}
const SLOPES:[i64;6]=[985,941,987,931,1005,977];
const OFFSETS:[i64;6]=[66995,2254420135,113611,2303802863,-109705,583512459];
fn main()->io::Result<()> {
    let a:Vec<String>=std::env::args().collect();
    if a.get(1).map(String::as_str)==Some("play"){
        assert_eq!(a.len(),4);return fs::write(&a[3],raw(&unpack(&fs::read(&a[2])?)));
    }
    assert_eq!(a.len(),7,"audit output original reverse permute both");
    assert_eq!(a[1],"audit");
    fs::create_dir_all(&a[2])?;
    let mut passed=[true;6];
    let mut report=String::new();
    let controls=[Law{lag:1,slope:0,offset:0},Law{lag:1,slope:1024,offset:0},Law{lag:30,slope:1024,offset:0}];
    for (arm,path) in ["original","block-reverse","seat-permute","both"].iter().zip(&a[3..]){
        let b=fs::read(path)?;assert_eq!(b.len(),531441*48);
        for channel in 0..6{
            let v:Vec<i64>=b.chunks_exact(48).map(|r|i64::from_le_bytes(r[channel*8..channel*8+8].try_into().unwrap())).collect();
            assert!(v.iter().all(|x|x.unsigned_abs()<=32768*65535));
            let test=v.len()*3/4;
            let l=Law{lag:2,slope:SLOPES[channel],offset:OFFSETS[channel]};
            let packet=pack(&v,l,test);
            let err=mae(&v,l,test,v.len());
            let best_error=controls.iter().map(|&c|mae(&v,c,test,v.len())).min().unwrap();
            let best_bytes=controls.iter().map(|&c|pack(&v,c,test).len()).min().unwrap();
            let pass=err<best_error&&packet.len()<best_bytes;
            passed[channel]&=pass;
            assert_eq!(unpack(&packet),v[test..]);
            let stem=format!("{}/{arm}-{channel}",a[2]);
            fs::write(format!("{stem}.law"),&packet)?;
            fs::write(format!("{stem}.expected"),raw(&v[test..]))?;
            let line=format!("LAW75|arm={arm}|channel={channel}|lag=2|error={err}|best_control_error={best_error}|paid={}|best_control_paid={best_bytes}|pass={}\n",packet.len(),u8::from(pass));
            print!("{line}");report.push_str(&line);
        }
    }
    let mut bank=String::from("LAW75|scope=wave_only|scale=1024|lag=2|source_run=47944433612|intervention_run=47950509408\n");
    for (i,&pass) in passed.iter().enumerate(){
        if pass{bank.push_str(&format!("CHANNEL|id={i}|slope={}|offset={}\n",SLOPES[i],OFFSETS[i]));}
    }
    let count=passed.iter().filter(|&&p|p).count();
    println!("LAW75_CANDIDATES|passed={count}|total=6|independent_replay=PENDING");
    fs::write(format!("{}/BANK.hbp",a[2]),bank)?;
    fs::write(format!("{}/METRICS.hbp",a[2]),report)
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test] fn roundtrip(){
        let v:Vec<i64>=(0..1000).map(|i|if i%2==0{1}else{-2}).collect();
        let l=Law{lag:2,slope:1024,offset:0};
        assert_eq!(mae(&v,l,750,1000),0);
        assert_eq!(unpack(&pack(&v,l,750)),v[750..]);
    }
}
