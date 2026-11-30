use std::{fs,env};
fn next(s:&mut u64)->u64{*s^=*s<<13;*s^=*s>>7;*s^=*s<<17;*s}
fn main(){
    let a=env::args().collect::<Vec<_>>();
    let mut s=20261129u64;
    let n=262144usize;
    let mut v=Vec::with_capacity(n);
    match a[1].as_str(){
        "random"=>for _ in 0..n{v.push(next(&mut s) as u8);},
        "ternary"=>for _ in 0..n{v.push((next(&mut s)%3) as u8);},
        "triples"=>while v.len()<n{let x=next(&mut s) as u8;v.extend([x,x.wrapping_add(1),x.wrapping_add(2)]);},
        "mixed"=>for i in 0..n{v.push(match i/(n/4){0=>0,1=>(next(&mut s)%3) as u8,2=>(i%256) as u8,_=>next(&mut s) as u8});},
        _=>panic!("source")
    }
    v.truncate(n);fs::write(&a[2],v).unwrap();
}
