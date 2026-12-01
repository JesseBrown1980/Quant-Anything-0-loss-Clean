// Appended inside a copy of original rust/src/main.rs, after verifying blob.
pub fn probabilities(path:&str)->Vec<u16>{load_key(path,2).expect("original key")}
pub fn encode_window(data:&[u8],p:&[u16])->Vec<u8>{
    let mut e=Enc::new();let(mut c1,mut c2)=(0usize,0usize);
    for &b in data{
        let base=((c2<<8)|c1)*256;let mut node=1;
        for k in (0..8).rev(){
            let bit=(b>>k)&1;e.bit(p[base+node],bit);node=(node<<1)|usize::from(bit);
        }
        c2=c1;c1=usize::from(b);
    }
    e.finish()
}
pub fn decode_window(data:&[u8],n:usize,p:&[u16])->Vec<u8>{
    let mut d=Dec::new(data);let(mut c1,mut c2)=(0usize,0usize);let mut out=Vec::with_capacity(n);
    for _ in 0..n{
        let base=((c2<<8)|c1)*256;let mut node=1;
        for _ in 0..8{node=(node<<1)|d.bit(p[base+node]);}
        let b=(node&255) as u8;out.push(b);c2=c1;c1=usize::from(b);
    }
    out
}
