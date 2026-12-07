//! CIPC72 bridge: exact routing from the other seat's TRIDST01 bank.
//! Source contract: cipc71_recurrent_trade.rs blob 1e95385359fe0fe039cdd4d9b185daa6f1699c39.
//! No affine wave coefficient is a byte predictor without a separate transfer test.
use std::io::{self,ErrorKind};
const CELLS:usize=1<<20;
const BLOCK:usize=4096;
pub(crate) fn load(b:&[u8])->io::Result<Vec<u16>>{
    let invalid=||io::Error::new(ErrorKind::InvalidData,"invalid TRIDST01 bank");
    if b.len()!=9+2*CELLS || &b[..9]!=b"TRIDST01\x01"{return Err(invalid());}
    let v:Vec<u16>=b[9..].chunks_exact(2).map(|p|u16::from_le_bytes([p[0],p[1]])).collect();
    if !v.iter().all(|&p|p>0&&p<65535){return Err(invalid());}
    Ok(v)
}
#[derive(Default)]
struct State {history:u32,phase:u8}
impl State{
    fn index(&self,node:usize)->usize{
        let mut h=((u64::from(self.history)<<8)|node as u64)*3+u64::from(self.phase);
        h=h.wrapping_mul(0x9e3779b97f4a7c15);
        h^=h>>29;h=h.wrapping_mul(0xbf58476d1ce4e5b9);
        ((h^(h>>32))as usize)&(CELLS-1)
    }
    fn bit(&mut self,b:i32){self.phase=(self.phase+if b==1{1}else{2})%3;}
    fn byte(&mut self,b:u8){self.history=(self.history<<8)|u32::from(b);}
}
pub(crate) struct Bridge<'a>{
    bank:Option<&'a [u16]>,state:State,bytes:u64,weights:[u64;128],
    group:usize,p:u64,q:u64,changed:u64,bits:u64,
}
impl<'a> Bridge<'a>{
    pub(crate) fn new(bank:Option<&'a [u16]>)->Self{
        assert!(bank.map_or(true,|x|x.len()==CELLS));
        Self{bank,state:State::default(),bytes:0,weights:[256;128],group:0,p:32768,q:32768,changed:0,bits:0}
    }
    pub(crate) fn begin(&mut self){
        if self.bank.is_some()&&self.bytes%BLOCK as u64==0{self.state=State::default();}
    }
    pub(crate) fn predict(&mut self,p:i32,node:usize,j:usize,matched:bool)->i32{
        let Some(bank)=self.bank else{return p;};
        self.group=(j*8+(p as usize*8/65536).min(7))*2+usize::from(matched);
        self.p=p as u64;self.q=u64::from(bank[self.state.index(node)]);
        let w=self.weights[self.group];
        let z=((self.p*(65536-w)+self.q*w+32768)/65536).clamp(1,65534) as i32;
        self.bits+=1;self.changed+=u64::from(z!=p);z
    }
    pub(crate) fn observe(&mut self,bit:i32){
        if self.bank.is_none(){return;}
        let w=self.weights[self.group];
        let(p,q)=if bit==1{(self.p,self.q)}else{(65536-self.p,65536-self.q)};
        let x=w*q;let y=(65536-w)*p;
        self.weights[self.group]=(1+x*65534/(x+y)).clamp(1,16384);
        self.state.bit(bit);
    }
    pub(crate) fn byte(&mut self,b:u8){
        if self.bank.is_some(){self.state.byte(b);self.bytes+=1;}
    }
    pub(crate) fn meter(&self,phase:&str){
        println!("TRIDST_BRIDGE|phase={phase}|active={}|bytes={}|bits={}|changed={}|weight_sum={}|bank_bytes={}",u8::from(self.bank.is_some()),self.bytes,self.bits,self.changed,self.weights.iter().sum::<u64>(),if self.bank.is_some(){9+2*CELLS}else{0});
    }
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test] fn bank_format(){
        let mut b=b"TRIDST01\x01".to_vec();for _ in 0..CELLS{b.extend(32768u16.to_le_bytes());}
        assert_eq!(load(&b).unwrap().len(),CELLS);
        b[9]=0;b[10]=0;assert!(load(&b).is_err());assert!(load(&b[..10]).is_err());
    }
    #[test] fn deterministic_route(){
        let mut a=State::default();let mut b=State::default();
        for byte in 0..=255u8{let mut node=1;
            for j in (0..8).rev(){assert_eq!(a.index(node),b.index(node));let bit=i32::from((byte>>j)&1);a.bit(bit);b.bit(bit);node=2*node+bit as usize;}
            a.byte(byte);b.byte(byte);
        }
    }
}
