// Appended to the pinned prior joined Quant8 source with its CLI renamed.
// Native archive uses original integer range payload, explicit context ID,
// full window SHA, and original eight-view digest. No model required to decode.
#[allow(dead_code)]
mod room_core;
mod gnn_fixed;
const GM:&[u8;8]=b"GNNCST01";
const GH:usize=75;
fn rank(scores:&[i64])->usize{
    (0..scores.len()).max_by_key(|&i|(scores[i],std::cmp::Reverse(i))).unwrap_or(0)
}
fn gnn_encode(mut input:impl Read,mut out:impl Write,key:&str,v1:&str,v2:&str)->io::Result<()>{
    let p=room_core::probabilities(key);
    let m1=gnn_fixed::Model::load(v1)?;let m2=gnn_fixed::Model::load(v2)?;
    let pp=ppower();let mut bank:VecDeque<(Vec<u8>,Q,[u8;32])>=VecDeque::new();
    let mut b=vec![0u8;W];let mut totals=[8u64;6];let mut hits=[0u64;4];let mut frames=0u64;let mut raw=0u64;
    let mut score_min=[i64::MAX;2];let mut score_max=[i64::MIN;2];let mut ties=[0u64;2];
    out.write_all(GM)?;
    loop{
        let n=read_block(&mut input,&mut b)?;if n==0{break;}
        let x=&b[..n];let h=sha256(x).0;let q=quant(x,&pp);
        let mut costs=Vec::new();let mut payload=Vec::new();let mut a=Vec::new();let mut c=Vec::new();
        let mut quant_dist=Vec::new();
        for id in 0..=bank.len(){
            let (res,pid,dist)=if id==0{(x.to_vec(),sha256(b"IDENTITY").0,u64::MAX)}
            else{
                let (prior,pq,ph)=&bank[id-1];
                if prior.len()!=n{break;}
                let z=x.iter().zip(prior).map(|(&u,&v)|u^v).collect::<Vec<_>>();
                (z,*ph,q.distance(pq))
            };
            // Digest-derived six-feature nodes; candidate PID is adapted to
            // SHA of its frozen byte window. Source bytes are not stringified.
            let s1=m1.score(&pid,&h);let s2=m2.score(&pid,&h);
            for (i,s) in [s1,s2].into_iter().enumerate(){score_min[i]=score_min[i].min(s);score_max[i]=score_max[i].max(s);}
            a.push(s1);c.push(s2);quant_dist.push(dist);
            let encoded=room_core::encode_window(&res,&p);
            if room_core::decode_window(&encoded,n,&p)!=res{return Err(bad());}
            costs.push(encoded.len()+GH);payload.push(encoded);
        }
        let qid=(0..costs.len()).min_by_key(|&i|(quant_dist[i],i)).unwrap();
        let v1id=rank(&a);let v2id=rank(&c);
        ties[0]+=u64::from(a.iter().all(|&v|v==a[0]));ties[1]+=u64::from(c.iter().all(|&v|v==c[0]));
        let oracle=(0..costs.len()).min_by_key(|&i|(costs[i],i)).unwrap();
        let selected=[0,qid,v1id,v2id].into_iter().min_by_key(|&i|(costs[i],i)).unwrap();
        for (i,id) in [0,qid,v1id,v2id,oracle,selected].into_iter().enumerate(){totals[i]+=costs[id] as u64;}
        for (i,id) in [qid,v1id,v2id,selected].into_iter().enumerate(){hits[i]+=u64::from(costs[id]==costs[oracle]);}
        let data=&payload[selected];
        out.write_all(&(n as u32).to_le_bytes())?;out.write_all(&[selected as u8,0,0])?;
        out.write_all(&(data.len() as u32).to_le_bytes())?;
        out.write_all(&h)?;out.write_all(&q.digest())?;out.write_all(data)?;
        frames+=1;raw+=n as u64;
        bank.push_front((x.to_vec(),q,h));if bank.len()>4{bank.pop_back();}
    }
    out.flush()?;
    eprintln!("GNN_ENCODE|raw_bytes={raw}|frames={frames}|identity_bytes={}|quant_rank_bytes={}|l4_v1_rank_bytes={}|l4_v2_rank_bytes={}|oracle_bytes={}|gate_bytes={}|quant_oracle_hits={}|l4_v1_oracle_hits={}|l4_v2_oracle_hits={}|gate_oracle_hits={}|v1_score_min={}|v1_score_max={}|v2_score_min={}|v2_score_max={}|v1_all_ties={}|v2_all_ties={}|weights=ORIGINAL_Q16|context=4|gnn_candidates=2",totals[0],totals[1],totals[2],totals[3],totals[4],totals[5],hits[0],hits[1],hits[2],hits[3],score_min[0],score_max[0],score_min[1],score_max[1],ties[0],ties[1]);
    Ok(())
}
fn gnn_decode(mut input:impl Read,mut out:impl Write,key:&str)->io::Result<()>{
    let p=room_core::probabilities(key);let pp=ppower();let mut bank:VecDeque<Vec<u8>>=VecDeque::new();
    let mut magic=[0;8];input.read_exact(&mut magic)?;if &magic!=GM{return Err(bad());}
    let(mut total,mut frames)=(0u64,0u64);
    loop{
        let mut head=[0u8;GH];let n=read_block(&mut input,&mut head)?;if n==0{break;}if n!=GH{return Err(bad());}
        let len=u32::from_le_bytes(head[..4].try_into().map_err(|_|bad())?) as usize;
        let id=usize::from(head[4]);let extent=u32::from_le_bytes(head[7..11].try_into().map_err(|_|bad())?) as usize;
        if len==0||len>W||id>bank.len()||head[5]!=0||head[6]!=0||extent>12*len+16{return Err(bad());}
        let mut enc=vec![0;extent];input.read_exact(&mut enc)?;
        let mut x=room_core::decode_window(&enc,len,&p);
        if room_core::encode_window(&x,&p)!=enc{return Err(bad());}
        if id!=0{
            let prior=&bank[id-1];if prior.len()!=len{return Err(bad());}
            for(v,c)in x.iter_mut().zip(prior){*v^=*c;}
        }
        if sha256(&x).0!=head[11..43]||quant(&x,&pp).digest()!=head[43..75]{return Err(bad());}
        out.write_all(&x)?;total+=len as u64;frames+=1;
        bank.push_front(x);if bank.len()>4{bank.pop_back();}
    }
    out.flush()?;eprintln!("GNN_DECODE|restored_bytes={total}|frames={frames}|sha_and_quant=PASS|model_required=0");Ok(())
}
fn main()->io::Result<()>{
    let a:Vec<String>=std::env::args().collect();
    let input=io::stdin().lock();let out=io::stdout().lock();
    match a.get(1).map(String::as_str){
        Some("encode") if a.len()==5=>gnn_encode(input,out,&a[2],&a[3],&a[4]),
        Some("decode") if a.len()==3=>gnn_decode(input,out,&a[2]),
        _=>Err(bad())
    }
}
