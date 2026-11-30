// Appended only to a temporary P-NP checkout after verifying the original blob.
// Calls the original banks_for, encode_block and decode_block unchanged.
#[cfg(test)]
mod comparative_funnel_contest {
    use super::*;
    #[test]
    fn decode_funnel_archive() {
        let archive=fs::read(std::env::var("CONTEST_ARCHIVE").unwrap()).unwrap();
        let n=u64::from_le_bytes(archive[..8].try_into().unwrap()) as usize;
        let mut at=8; let mut events=Vec::new();
        while at<archive.len(){events.extend(decode_block(&archive,&mut at,1).unwrap());}
        assert_eq!(events.len(),(n*8+99)/100*100);
        assert!(events[n*8..].iter().all(|&v|v==0));
        events.truncate(n*8);
        let bytes=events.chunks_exact(8).map(|x|x.iter().fold(0u8,|a,&b|(a<<1)|b)).collect::<Vec<_>>();
        fs::write(std::env::var("CONTEST_RESTORED").unwrap(),bytes).unwrap();
    }
    #[test]
    fn common_byte_input() {
        let input=fs::read(std::env::var("CONTEST_INPUT").unwrap()).unwrap();
        let output=std::env::var("CONTEST_OUT").unwrap();
        let mut events=Vec::with_capacity(input.len()*8);
        for &v in &input { for bit in (0..8).rev() {events.push((v>>bit)&1);} }
        let n=events.len();
        while events.len()%100!=0 {events.push(0);}
        let mut identity=(input.len() as u64).to_le_bytes().to_vec();
        let mut selected=identity.clone();
        let mut wins=0usize;
        for block in events.chunks_exact(100) {
            let banks=banks_for(block,1).unwrap();
            let base=encode_block(0,&banks).unwrap();
            identity.extend_from_slice(&base);
            let mut best=base;
            for id in 1..40 {
                let candidate=encode_block(id,&banks).unwrap();
                if candidate.len()<best.len(){best=candidate;}
            }
            wins+=usize::from(best[0]!=0);
            selected.extend_from_slice(&best);
        }
        for (name,archive) in [("identity",identity),("omnibit",selected)] {
            let size=u64::from_le_bytes(archive[..8].try_into().unwrap()) as usize;
            let mut at=8;
            let mut restored=Vec::new();
            while at<archive.len(){restored.extend(decode_block(&archive,&mut at,1).unwrap());}
            assert_eq!(size,input.len());
            assert!(restored[n..].iter().all(|&v|v==0));
            restored.truncate(n);
            let bytes=restored.chunks_exact(8).map(|x|x.iter().fold(0u8,|a,&b|(a<<1)|b)).collect::<Vec<_>>();
            assert_eq!(bytes,input);
            fs::write(format!("{output}/{name}.bin"),&archive).unwrap();
            fs::write(format!("{output}/{name}.restored"),bytes).unwrap();
            println!("OMNI_CONTEST|arm={name}|input={size}|archive={}|blocks={}|nonidentity={wins}|restore=EXACT",archive.len(),events.len()/100);
        }
    }
}
