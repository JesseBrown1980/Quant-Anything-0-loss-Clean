// Test-only adapter appended after verifying the original P-NP source blob.
// Original predictor, fit, range encoder/decoder and Omega operators unchanged.
#[cfg(test)]
mod wiki_predictive_contest {
    use super::*;
    use crate::omega_operator_catalog::{apply_operator,invert_operator};
    const TRAIN:usize=8000;
    const VALID:usize=4000;
    const PREFIX:usize=TRAIN+VALID;
    const FRAME:usize=8000;
    fn plane(bytes:&[u8],bit:usize)->Vec<u8>{
        bytes.iter().map(|v|(v>>bit)&1).collect()
    }
    fn take<'a>(b:&'a[u8],at:&mut usize,n:usize)->&'a[u8]{
        let end=at.checked_add(n).unwrap();
        let s=&b[*at..end];*at=end;s
    }
    fn model_for(train:&[u8],valid:&[u8])->Model{
        let mut fit=stochastic::fit(train).unwrap();
        // Original snapshot rejects degenerate endpoints; prediction already
        // clamps to the same interval. This adapter records the clipped prior.
        fit.prior=fit.prior.clamp(1,9999);
        let choice=stochastic::select(&stochastic::score(valid,&fit).unwrap());
        Model{choice,fit}
    }
    fn trained(input:&[u8],op:u8)->(Vec<Model>,usize){
        let train=apply_operator(op,&input[..TRAIN]).unwrap();
        let valid=apply_operator(op,&input[TRAIN..PREFIX]).unwrap();
        let mut models=Vec::new();let mut cost=0;
        for bit in 0..8{
            let t=plane(&train,bit);let v=plane(&valid,bit);
            let m=model_for(&t,&v);
            cost+=model_bytes(&m).len()+2+4+range_encode(&v,&m,&mut stochastic::Context::new()).unwrap().len();
            models.push(m);
        }
        (models,cost)
    }
    fn encode(input:&[u8],op:u8,carry:bool,models:&[Model])->Vec<u8>{
        let mut out=b"PNPWIK01".to_vec();
        out.extend_from_slice(&(input.len() as u64).to_le_bytes());
        out.push(op);out.push(u8::from(carry));out.extend_from_slice(hash_bytes(input).as_bytes());
        out.extend_from_slice(&input[..PREFIX]);
        for m in models{
            let b=model_bytes(m);put_u16(&mut out,b.len()).unwrap();out.extend(b);
        }
        let mut contexts=[stochastic::Context::new();8];
        for frame in input[PREFIX..].chunks(FRAME){
            let mut padded=frame.to_vec();padded.resize(FRAME,0);
            let b=apply_operator(op,&padded).unwrap();
            for bit in 0..8{
                if !carry{contexts[bit]=stochastic::Context::new();}
                let payload=range_encode(&plane(&b,bit),&models[bit],&mut contexts[bit]).unwrap();
                put_u32(&mut out,payload.len()).unwrap();out.extend(payload);
            }
        }
        out
    }
    fn decode(archive:&[u8])->Vec<u8>{
        assert!(archive.starts_with(b"PNPWIK01"));let mut at=8;
        let n=usize::try_from(u64::from_le_bytes(take(archive,&mut at,8).try_into().unwrap())).unwrap();
        assert!((PREFIX..=100_000_000).contains(&n));
        let op=take(archive,&mut at,1)[0];assert!(op<40);
        let mode=take(archive,&mut at,1)[0];assert!(mode<=1);
        let sha=take(archive,&mut at,64).to_vec();
        let mut output=take(archive,&mut at,PREFIX).to_vec();
        let mut models=Vec::new();
        for _ in 0..8{let len=u16_read(archive,&mut at).unwrap();models.push(parse_model(take(archive,&mut at,len)).unwrap());}
        let mut contexts=[stochastic::Context::new();8];
        while output.len()<n{
            let mut b=vec![0u8;FRAME];
            for bit in 0..8{
                if mode==0{contexts[bit]=stochastic::Context::new();}
                let len=u32_read(archive,&mut at).unwrap();
                let p=take(archive,&mut at,len);
                let bits=range_decode(p,FRAME,&models[bit],&mut contexts[bit]).unwrap();
                for (v,s) in b.iter_mut().zip(bits){*v|=s<<bit;}
            }
            let plain=invert_operator(op,&b).unwrap();
            let count=(n-output.len()).min(FRAME);
            assert!(plain[count..].iter().all(|&v|v==0));
            output.extend_from_slice(&plain[..count]);
        }
        assert_eq!(at,archive.len());
        assert_eq!(hash_bytes(&output).as_bytes(),sha.as_slice());
        output
    }
    #[test]
    fn encode_candidates(){
        let input=fs::read(std::env::var("WIKI_INPUT").unwrap()).unwrap();
        let dir=std::env::var("WIKI_OUT").unwrap();
        assert!(input.len()>=PREFIX);
        let mut candidates=(0..40u8).map(|op|{let(m,c)=trained(&input,op);(c,op,m)}).collect::<Vec<_>>();
        candidates.sort_by_key(|x|(x.0,x.1));
        let (cost,op,models)=&candidates[0];
        println!("PNP_VALIDATION|operators=40|winner={op}|cost={cost}|train_bytes=8000|validation_bytes=4000");
        let (_,_,identity)=candidates.iter().find(|x|x.1==0).unwrap();
        for (name,id,carry,m) in [("identity-reset",0,false,identity),("identity-carry",0,true,identity),("omega-carry",*op,true,models)]{
            let now=Instant::now();
            let a=encode(&input,id,carry,m);
            fs::write(format!("{dir}/{name}.bin"),&a).unwrap();
            println!("PNP_ENCODE|arm={name}|operator={id}|archive_bytes={}|model_bytes={}|elapsed_ns={}",a.len(),m.iter().map(|x|model_bytes(x).len()).sum::<usize>(),now.elapsed().as_nanos());
        }
    }
    #[test]
    fn reverse_candidate(){
        let archive=fs::read(std::env::var("WIKI_ARCHIVE").unwrap()).unwrap();
        let now=Instant::now();
        let restored=decode(&archive);
        fs::write(std::env::var("WIKI_RESTORED").unwrap(),&restored).unwrap();
        println!("PNP_REVERSE|bytes={}|sha256={}|elapsed_ns={}",restored.len(),hash_bytes(&restored),now.elapsed().as_nanos());
    }
    #[test]
    fn negative_controls(){
        let input=(0..24017).map(|i|(i%251) as u8).collect::<Vec<_>>();
        let(m,_)=trained(&input,0);let a=encode(&input,0,true,&m);
        assert_eq!(decode(&a),input);
        for i in [0,16,18,82,a.len()-1]{
            let mut damaged=a.clone();damaged[i]^=1;
            assert!(std::panic::catch_unwind(||decode(&damaged)).is_err());
        }
        assert!(std::panic::catch_unwind(||decode(&a[..a.len()-1])).is_err());
        println!("PNP_NEGATIVE_PASS|controls=6");
    }
}
