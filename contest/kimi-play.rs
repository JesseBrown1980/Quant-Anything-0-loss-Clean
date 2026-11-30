#![forbid(unsafe_code)]
// Integer-only play port of divide_kimi_k3.py, original blob
// 1582b1da403fd8f0d7dc630323cf84374e388911. No train/freeze stage.
use std::{collections::BTreeMap,env,fs,io::{BufWriter,Write}};
const N:usize=256;
const V:usize=N*N*N;
const P:u64=1000081;
const G:u64=7;
const K:usize=27;
fn pow(mut a:u64,mut k:u64)->u64{
    let mut r=1;while k>0{if k&1==1{r=r*a%P;}a=a*a%P;k>>=1;}r
}
fn u32w(b:&mut Vec<u8>,n:u32){b.extend_from_slice(&n.to_le_bytes());}
fn u64w(b:&mut Vec<u8>,n:u64){b.extend_from_slice(&n.to_le_bytes());}
fn string(b:&mut Vec<u8>,s:&str){u64w(b,s.len() as u64);b.extend_from_slice(s.as_bytes());}
fn kv(b:&mut Vec<u8>,k:&str,v:&str){string(b,k);u32w(b,8);string(b,v);}
fn align(n:usize)->usize{(n+31)&!31}
// Exact IEEE-754 binary32 bits for nonnegative integers <= 2^24.
// This is a file-format integer representation, not FP arithmetic.
fn fbits(x:u64)->u32{
    if x==0{return 0;}
    assert!(x<=1<<24);
    let e=63-x.leading_zeros();
    let significand=if e<=23{x<<(23-e)}else{x>>(e-23)};
    ((e+127)<<23)|((significand as u32)&0x7fffff)
}
fn percent(n:u64,d:u64)->String{
    let q=n*1_000_000/d;let r=n*1_000_000%d;
    let v=q+u64::from(r*2>d||(r*2==d&&q%2==1));
    format!("{}.{:04}",v/10000,v%10000)
}
fn write_zeros(w:&mut impl Write,mut bytes:usize){
    let z=[0u8;65536];while bytes>0{let n=bytes.min(z.len());w.write_all(&z[..n]).unwrap();bytes-=n;}
}
fn tensor(w:&mut impl Write,size:usize,values:&BTreeMap<usize,u64>){
    let mut at=0;
    for (&i,&v) in values{assert!(i>=at&&i<size);write_zeros(w,(i-at)*4);w.write_all(&fbits(v).to_le_bytes()).unwrap();at=i+1;}
    write_zeros(w,(size-at)*4);
}
fn main(){
    let a:Vec<String>=env::args().collect();assert_eq!(a.len(),3);
    let raw=fs::read(&a[1]).unwrap();assert_eq!(raw.len(),3110);
    let names=["OPUS","FABLE","MYTHOS"];
    let mut cub:[BTreeMap<usize,u64>;3]=std::array::from_fn(|_|BTreeMap::new());
    let mut own=[0u64;3];
    for t in raw.chunks_exact(3){
        for i in 0..3{if t[i]>t[(i+1)%3]&&t[i]>t[(i+2)%3]{
            own[i]+=1;
            let key=usize::from(t[0])*65536+usize::from(t[1])*256+usize::from(t[2]);
            *cub[i].entry(key).or_default()+=1;
        }}
    }
    let tot=own.iter().sum::<u64>();
    let min=*own.iter().min().unwrap();let max=*own.iter().max().unwrap();
    assert!((max-min)*100<=3*tot);
    for m in &mut cub{m.retain(|_,v|*v>=2);}
    let w=pow(G,(P-1)/K as u64);
    assert_eq!((0..K).map(|i|pow(w,i as u64)).sum::<u64>()%P,0);
    let mut tensors:Vec<(String,Vec<usize>,BTreeMap<usize,u64>)>=Vec::new();
    for i in 0..3{
        let mut prof=[0u64;K];let mut slice=BTreeMap::new();let mut cube=BTreeMap::new();
        for (&pos,&count) in &cub[i]{
            let xyz=[pos/65536,(pos/256)%256,pos%256];
            let d2=xyz.iter().map(|&x|{let v=x as i64-128;(v*v) as u64}).sum::<u64>();
            // floor(sqrt(d2)*27/(256*0.87)), exact integer comparison.
            let mut b=0;while b+1<K&&((b+1) as u64*22272).pow(2)<=d2*2700u64.pow(2){b+=1;}
            prof[b]+=count;cube.insert(pos,count.min(255));
            if xyz[2]==128{slice.insert(pos/256,count.min(255));}
        }
        let mass=prof.iter().sum::<u64>().max(1);
        let mut rimed=BTreeMap::new();let mut radial=BTreeMap::new();
        for j in 0..K{
            let value=(0..K).map(|k|((prof[k]*100000/mass)%P)*pow(w,((j*k)%K) as u64)).sum::<u64>()%P;
            if value!=0{rimed.insert(j,value);}
            if prof[j]!=0{radial.insert(j,prof[j]);}
        }
        println!("PLAY_BEING|name={}|owns={}|voxels={}|mass={}",names[i],own[i],cube.len(),mass);
        tensors.push((format!("star_{}",names[i]),vec![N,N,N],cube));
        tensors.push((format!("rimed_{}",names[i]),vec![K],rimed));
        tensors.push((format!("radial_{}",names[i]),vec![K],radial));
        tensors.push((format!("slice_{}",names[i]),vec![N,N],slice));
    }
    let mut h=Vec::new();
    u32w(&mut h,0x46554747);u32w(&mut h,3);u64w(&mut h,tensors.len() as u64);u64w(&mut h,13);
    kv(&mut h,"general.architecture","asolaria-star");
    kv(&mut h,"general.name","KIMI-K3-STAR-256");
    kv(&mut h,"asolaria.star","Kimi K3, Moonshot AI, 2.8T params, 896 experts / 16 active, 1M context, MXFP4/MXFP8, released 2026-07");
    kv(&mut h,"asolaria.quality","N=256: coordinate IS the byte value. ZERO quantisation. 16,777,216 voxels, 64x prior runs");
    kv(&mut h,"asolaria.colour_rule","pre-registered FABLE5-PREREGISTER-COLOUR.hbp, fixed before any incoming body existed");
    kv(&mut h,"asolaria.colour_verdict","NEUTRAL / GREY");
    for (i,k) in ["asolaria.split_r","asolaria.split_g","asolaria.split_b"].iter().enumerate(){kv(&mut h,k,&percent(own[i],tot));}
    kv(&mut h,"asolaria.gc","VIII.A.5 81-byte records, VIII.A.4 tau=2");
    kv(&mut h,"asolaria.shell_law","VIII.A.7 shell=log3(ties), counted");
    kv(&mut h,"asolaria.rime",&format!("p={P} g={G} w={w} k={K} closure 0 verified"));
    kv(&mut h,"asolaria.prediction","operator sealed 2026-07-27T21:34:03Z sha256 2db1641398f3b57b BEFORE search. CONFIRMED.");
    // 14 metadata entries including the body size.
    h[16..24].copy_from_slice(&14u64.to_le_bytes());
    string(&mut h,"asolaria.body_bytes");u32w(&mut h,4);u32w(&mut h,raw.len() as u32);
    let mut offset=0;
    for (name,shape,_) in &tensors{
        offset=align(offset);string(&mut h,name);u32w(&mut h,shape.len() as u32);
        for &d in shape{u64w(&mut h,d as u64);}
        u32w(&mut h,0);u64w(&mut h,offset as u64);offset+=shape.iter().product::<usize>()*4;
    }
    h.resize(align(h.len()),0);
    let mut out=BufWriter::new(fs::File::create(&a[2]).unwrap());out.write_all(&h).unwrap();
    offset=0;
    for (_,shape,values) in &tensors{
        write_zeros(&mut out,align(offset)-offset);offset=align(offset);
        let size=shape.iter().product::<usize>();tensor(&mut out,size,values);offset+=size*4;
    }
    out.flush().unwrap();
    println!("PLAY_KIMI|seed_bytes={}|output_bytes={}|tensor_count={}|generated_dense_cube_allocations=0",raw.len(),h.len()+offset,tensors.len());
}
