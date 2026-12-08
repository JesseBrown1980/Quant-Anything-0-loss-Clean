#![forbid(unsafe_code)]
use std::{fs,io};
const SCALE:i128=1024;
#[derive(Clone,Copy,Debug)]
struct Law { lag:usize, slope:i64, offset:i64 }
fn prediction(l:Law,x:i64)->i64 { ((i128::from(l.slope)*i128::from(x)+i128::from(l.offset))/SCALE) as i64 }
fn fit(v:&[i64],lag:usize,end:usize)->Law {
    let (mut sx,mut sy,mut xx,mut xy)=(0i128,0i128,0i128,0i128);
    let n=(end-lag) as i128;
    for i in lag..end {let x=i128::from(v[i-lag]);let y=i128::from(v[i]);sx+=x;sy+=y;xx+=x*x;xy+=x*y;}
    let den=n*xx-sx*sx;
    let slope=if den==0 {0} else {((n*xy-sx*sy)*SCALE/den).clamp(-4*SCALE,4*SCALE)};
    let offset=(sy*SCALE-slope*sx)/n;
    Law{lag,slope:slope as i64,offset:offset as i64}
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
// All three policies share this exact wire grammar and player.
const N:usize=531441;
const TEST:usize=N*3/4;
const ARMS:[&str;3]=["block-reverse","seat-permute","both"];
fn word(b:&[u8],p:usize)->i64{i64::from_le_bytes(b[p..p+8].try_into().unwrap())}
fn read_bank(path:&str)->[Law;6]{
    let b=fs::read(path).expect("initial law bank");assert_eq!(b.len(),96);
    std::array::from_fn(|i|Law{lag:2,slope:word(&b,i*16),offset:word(&b,i*16+8)})
}
fn same(a:Law,b:Law)->bool{a.lag==b.lag&&a.slope==b.slope&&a.offset==b.offset}
fn select(v:&[i64],old:Law,fresh:Law)->Law{
    let t=N/2;
    // Compare validation bytes only; charge a 16-byte coefficient update.
    let cost=|l:Law|pack(&v[..TEST],l,t).len()+if same(l,old){0}else{16};
    if cost(fresh)<cost(old){fresh}else{old}
}
fn encode(v:&[i64],prior:Law,l:Law)->Vec<u8>{
    let w=pack(v,l,TEST);
    let mut out=vec![u8::from(!same(prior,l))];
    if out[0]==1{out.extend(l.slope.to_le_bytes());out.extend(l.offset.to_le_bytes());}
    out.extend(&w[40..]);out
}
fn decode(b:&[u8],prior:Law)->(Law,Vec<i64>){
    let (l,off)=match b[0]{0=>(prior,1),1=>(Law{lag:2,slope:word(b,1),offset:word(b,9)},17),_=>panic!("bad update")};
    assert!((-4096..=4096).contains(&l.slope));
    let mut packet=b"WAVELAW1".to_vec();
    for x in [2,l.slope,l.offset,(N-TEST)as i64]{packet.extend(x.to_le_bytes());}
    packet.extend(&b[off..]);(l,unpack(&packet))
}
fn main()->io::Result<()>{
    let a:Vec<String>=std::env::args().collect();
    if a[1]=="freeze"{
        assert_eq!(a.len(),8);
        let mode=a[2].as_str();assert!(matches!(mode,"frozen"|"fresh"|"inherit"));
        let mut state=read_bank(&a[3]);let root=&a[4];
        fs::create_dir_all(root)?;
        for (g,path) in a[5..].iter().enumerate(){
            let b=fs::read(path)?;assert_eq!(b.len(),N*48);
            let mut updates=0;let mut bytes=0;let mut errors=0u128;
            for ch in 0..6{
                let v:Vec<i64>=b.chunks_exact(48).map(|r|word(r,ch*8)).collect();
                assert!(v.iter().all(|x|x.unsigned_abs()<=32768*65535));
                let prior=state[ch];
                let fitted=fit(&v,2,N/2);
                let chosen=match mode{"frozen"=>prior,"fresh"=>fitted,_=>select(&v,prior,fitted)};
                let wire=encode(&v,prior,chosen);let (next,restored)=decode(&wire,prior);
                assert!(same(next,chosen));assert_eq!(restored,v[TEST..]);
                updates+=usize::from(!same(prior,chosen));bytes+=wire.len();
                errors+=(TEST..N).map(|i|u128::from((v[i]-prediction(chosen,v[i-2])).unsigned_abs())).sum::<u128>();
                fs::write(format!("{root}/g{g}-c{ch}.wire"),wire)?;
                state[ch]=chosen;
            }
            println!("INHERIT79_GEN|mode={mode}|gen={g}|population={}|updates={updates}|wire_bytes={bytes}|heldout_abs_error={errors}",ARMS[g]);
        }
    }else{
        assert_eq!(a[1],"play");assert_eq!(a.len(),5);
        let mut state=read_bank(&a[2]);let root=&a[3];let out=&a[4];fs::create_dir_all(out)?;
        for g in 0..3{for ch in 0..6{
            let (next,v)=decode(&fs::read(format!("{root}/g{g}-c{ch}.wire"))?,state[ch]);
            state[ch]=next;fs::write(format!("{out}/g{g}-c{ch}.bin"),raw(&v))?;
        }}
    }Ok(())
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]fn inherited_header(){
        let v:Vec<i64>=(0..N).map(|i|if i%2==0{7}else{-3}).collect();
        let l=Law{lag:2,slope:1024,offset:0};
        let b=encode(&v,l,l);assert_eq!(b[0],0);assert_eq!(decode(&b,l).1,v[TEST..]);
        let prior=Law{lag:2,slope:0,offset:0};
        let b=encode(&v,prior,l);assert_eq!(b[0],1);assert_eq!(decode(&b,prior).1,v[TEST..]);
    }
}
