// Test-only appended adapter. Original BrownSlice, CenterColumn and signed
// varint functions remain byte-identical at pinned P-NP source.
#[cfg(test)]
pub(crate) mod wiki_brown_contest {
    use super::*;
    use std::{fs,env};
    const BLOCK:usize=27*729;
    fn take<'a>(b:&'a[u8],at:&mut usize,n:usize)->&'a[u8]{
        let end=at.checked_add(n).unwrap();
        let v=&b[*at..end];*at=end;v
    }
    pub(crate) fn encode(input:&[u8],compact:bool)->Vec<u8>{
        let mut out=b"BRWNWIK1".to_vec();
        out.push(u8::from(compact));
        out.extend_from_slice(&(input.len() as u64).to_le_bytes());
        out.extend_from_slice(hash_bytes(input).as_bytes());
        for block in input.chunks(BLOCK){
            let mut cols=Vec::new();
            for room in block.chunks(27){
                let mut a=[0i64;27];
                for (v,&x) in a.iter_mut().zip(room){*v=i64::from(x);}
                if !compact{
                    let s=BrownSlice::freeze(&a);
                    out.extend_from_slice(&(s.paid_bytes() as u16).to_le_bytes());
                    out.extend_from_slice(s.serialized());
                }else{
                    for j in 0..9{
                        cols.push(CenterColumn::freeze([a[j],a[j+9],a[j+18]]));
                    }
                }
            }
            if compact{
                for c in &cols{out.push(u8::try_from(c.center).unwrap());}
                for c in &cols{put_signed(c.negative,&mut out);}
                for c in &cols{put_signed(c.positive,&mut out);}
                for group in cols.chunks(5){
                    let mut v=0u8;let mut factor=1u8;
                    for c in group{v+=c.remainder*factor;factor*=3;}
                    out.push(v);
                }
            }
        }
        out
    }
    pub(crate) fn decode(input:&[u8])->Vec<u8>{
        assert!(input.starts_with(b"BRWNWIK1"));
        let mut at=8;
        let compact=take(input,&mut at,1)[0];assert!(compact<2);
        let n=usize::try_from(u64::from_le_bytes(take(input,&mut at,8).try_into().unwrap())).unwrap();
        assert!(n<=100_000_000);
        let expected=take(input,&mut at,64);
        let mut out=Vec::with_capacity(n);
        for block in (0..n).step_by(BLOCK){
            let count=(n-block).min(BLOCK);
            let rooms=(count+26)/27;
            let mut values=Vec::with_capacity(rooms*27);
            if compact==0{
                for _ in 0..rooms{
                    let len=u16::from_le_bytes(take(input,&mut at,2).try_into().unwrap()) as usize;
                    let s=BrownSlice::load(take(input,&mut at,len).to_vec()).unwrap();
                    for v in s.play().unwrap(){values.push(u8::try_from(v).unwrap());}
                }
            }else{
                let k=rooms*9;
                let center=take(input,&mut at,k);
                let neg=(0..k).map(|_|get_signed(input,&mut at).unwrap()).collect::<Vec<_>>();
                let pos=(0..k).map(|_|get_signed(input,&mut at).unwrap()).collect::<Vec<_>>();
                let mut rem=Vec::new();
                for &b in take(input,&mut at,(k+4)/5){
                    assert!(b<243);let mut x=b;
                    for _ in 0..5{rem.push(x%3);x/=3;}
                }
                assert!(rem[k..].iter().all(|&x|x==0));
                for r in 0..rooms{
                    let mut a=[0u8;27];
                    for j in 0..9{
                        let i=r*9+j;
                        let v=CenterColumn{center:i128::from(center[i]),negative:neg[i],positive:pos[i],remainder:rem[i]}.play().unwrap();
                        for z in 0..3{a[j+9*z]=u8::try_from(v[z]).unwrap();}
                    }
                    values.extend(a);
                }
            }
            assert!(values[count..].iter().all(|&x|x==0));
            out.extend_from_slice(&values[..count]);
        }
        assert_eq!(at,input.len());
        assert_eq!(hash_bytes(&out).as_bytes(),expected);
        out
    }
    #[test]
    fn prepare(){
        let a=fs::read(env::var("BROWN_INPUT").unwrap()).unwrap();
        let dir=env::var("BROWN_OUT").unwrap();
        for (name,compact) in [("original-slices",false),("compact-columns",true)]{
            let wire=encode(&a,compact);
            assert_eq!(decode(&wire),a);
            fs::write(format!("{dir}/{name}.bin"),&wire).unwrap();
            println!("BROWN_PREP|mode={name}|source_bytes={}|representation_bytes={}|source_sha256={}",a.len(),wire.len(),hash_bytes(&a));
        }
    }
    #[test]
    fn reverse(){
        let a=fs::read(env::var("BROWN_ARCHIVE").unwrap()).unwrap();
        let v=decode(&a);
        fs::write(env::var("BROWN_RESTORED").unwrap(),&v).unwrap();
        println!("BROWN_REVERSE|bytes={}|sha256={}",v.len(),hash_bytes(&v));
    }
    #[test]
    fn negatives(){
        for n in [0,1,26,27,28,BLOCK-1,BLOCK,BLOCK+1]{
            let a=(0..n).map(|i|((i*251+43)%256) as u8).collect::<Vec<_>>();
            for compact in [false,true]{
                let wire=encode(&a,compact);
                assert_eq!(decode(&wire),a);
                for i in [0,8,17,wire.len()-1]{
                    let mut bad=wire.clone();bad[i]^=128;
                    assert!(std::panic::catch_unwind(||decode(&bad)).is_err());
                }
                assert!(std::panic::catch_unwind(||decode(&wire[..wire.len()-1])).is_err());
            }
        }
        println!("BROWN_NEGATIVES_PASS|roundtrips=16|mutations=80");
    }
}
