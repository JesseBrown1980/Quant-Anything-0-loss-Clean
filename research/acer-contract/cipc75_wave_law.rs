#![forbid(unsafe_code)]
use std::{fs,io};
const SCALE:i128=1024;
const LAGS:[usize;25]=[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,27,30,60,81,90,243,729,2187,6561];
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
fn main()->io::Result<()>{
    let a:Vec<String>=std::env::args().collect();
    assert_eq!(a.len(),4);
    if a[1]=="play"{return fs::write(&a[3],raw(&unpack(&fs::read(&a[2])?)));}
    assert_eq!(a[1],"fit");
    let b=fs::read(&a[2])?;assert_eq!(b.len(),531441*48);fs::create_dir_all(&a[3])?;
    for channel in 0usize..6 {
        let v:Vec<i64>=b.chunks_exact(48).map(|r|i64::from_le_bytes(r[channel*8..channel*8+8].try_into().unwrap())).collect();
        let train=v.len()/2;let test=v.len()*3/4;
        let zero=Law{lag:1,slope:0,offset:0};
        let mut simple=zero;
        let mut simple_score=mae(&v,zero,train,test);
        let mut affine=fit(&v,1,train);
        let mut affine_score=mae(&v,affine,train,test);
        for lag in LAGS {
            let l=Law{lag,slope:1024,offset:0};
            let s=mae(&v,l,train,test);
            if s<simple_score{simple=l;simple_score=s;}
            let l=fit(&v,lag,train);let s=mae(&v,l,train,test);
            if s<affine_score{affine=l;affine_score=s;}
        }
        let s=mae(&v,simple,test,v.len());
        let t=mae(&v,affine,test,v.len());
        let same=Law{lag:affine.lag,slope:1024,offset:0};
        let same_err=mae(&v,same,test,v.len());
        let a_payload=pack(&v,affine,test);
        let s_payload=pack(&v,simple,test);
        let same_payload=pack(&v,same,test);
        let use_affine=affine_score<simple_score;
        let payload=if use_affine{&a_payload}else{&s_payload};
        assert_eq!(unpack(payload),v[test..]);
        let prefix=format!("{}/channel-{channel}",a[3]);
        fs::write(format!("{prefix}.law"),payload)?;
        fs::write(format!("{prefix}.expected"),raw(&v[test..]))?;
        println!("GEOMETRY_LAW|channel={channel}|simple_lag={}|simple_slope_q10={}|affine_lag={}|slope_q10={}|offset_q10={}|val_simple={simple_score}|val_affine={affine_score}|test_simple={s}|test_affine={t}|test_same_lag={same_err}|paid_simple={}|paid_affine={}|paid_same_lag={}|selected_affine={}|predictive_pass={}|json=0",simple.lag,simple.slope,affine.lag,affine.slope,affine.offset,s_payload.len(),a_payload.len(),same_payload.len(),u8::from(use_affine),u8::from(use_affine&&t<s&&t<same_err&&a_payload.len()<s_payload.len()&&a_payload.len()<same_payload.len()));
    }
    Ok(())
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test] fn exact(){let v:Vec<i64>=(0..1000).map(|i|i%3-1).collect();let l=fit(&v,3,500);assert_eq!(mae(&v,l,500,1000),0);assert_eq!(unpack(&pack(&v,l,750)),v[750..]);}
    #[test] fn signs(){let v=[0,-1,1,i64::MIN,i64::MAX];let mut b=Vec::new();for x in v{put(&mut b,x);}let mut i=0;for x in v{assert_eq!(take(&b,&mut i),x);}}
}
