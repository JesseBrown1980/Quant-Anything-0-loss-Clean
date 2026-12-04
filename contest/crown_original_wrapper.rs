// Original Crown source is included unchanged at build time; the wrapper
// calls the exact original compressor and decoder, excluding legacy CLI reporting.
#[allow(dead_code)]
mod crown {
    include!(env!("CROWN_SOURCE"));
    pub fn encode(data:&[u8])->Vec<u8>{compress(data,10)}
    pub fn decode(data:&[u8],n:usize)->Vec<u8>{decompress(data,n,10)}
}
fn main(){
    let a=std::env::args().collect::<Vec<_>>();
    let data=std::fs::read(&a[2]).unwrap();
    if a[1]=="encode"{
        let mut out=(data.len() as u64).to_le_bytes().to_vec();
        out.extend(crown::encode(&data));
        std::fs::write(&a[3],out).unwrap();
    }else{
        let n=u64::from_le_bytes(data[..8].try_into().unwrap()) as usize;
        std::fs::write(&a[3],crown::decode(&data[8..],n)).unwrap();
    }
}
