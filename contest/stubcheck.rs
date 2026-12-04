// Include the source-pinned original Quant SHA-256 implementation unchanged.
#[allow(dead_code)]
mod quant {
    include!(env!("QUANT_SOURCE"));
    pub fn stub(room:&[u8])->[u8;8]{
        let mut h=Sha256::new();h.update(room);let hex=h.hex();
        let mut b=[0;8];
        for (i,v) in b.iter_mut().enumerate(){*v=u8::from_str_radix(&hex[i*2..i*2+2],16).unwrap();}
        b
    }
}
use std::{fs::File,io::{BufReader,Read}};
fn main()->std::io::Result<()>{
    let a=std::env::args().collect::<Vec<_>>();
    let mut rooms=BufReader::new(File::open(&a[1])?);
    let mut stubs=BufReader::new(File::open(&a[2])?);
    let mut room=[0;3200];let mut count=0u64;
    loop{
        if rooms.read(&mut room[..1])?==0{break;}
        rooms.read_exact(&mut room[1..])?;
        let mut stub=[0;8];stubs.read_exact(&mut stub)?;
        assert_eq!(quant::stub(&room),stub);count+=1;
    }
    let mut end=[0];assert_eq!(stubs.read(&mut end)?,0);
    println!("STUBCHECK|rooms={count}|status=PASS");Ok(())
}
