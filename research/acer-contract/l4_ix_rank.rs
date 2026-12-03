#![forbid(unsafe_code)]
use std::io::{self,BufRead};
mod gnn_fixed;
fn digest(s:&str)->[u8;32]{
    assert_eq!(s.len(),64);
    std::array::from_fn(|i|u8::from_str_radix(&s[i*2..i*2+2],16).expect("hex digest"))
}
fn main()->io::Result<()>{
    let args:Vec<String>=std::env::args().collect();
    assert_eq!(args.len(),3);
    let a=gnn_fixed::Model::load(&args[1])?;
    let b=gnn_fixed::Model::load(&args[2])?;
    for line in io::stdin().lock().lines(){
        let line=line?;
        let t:Vec<&str>=line.split_whitespace().collect();
        assert_eq!(t.len(),2);
        let x=digest(t[0]);let y=digest(t[1]);
        println!("{} {}",a.score(&x,&y),b.score(&x,&y));
    }
    Ok(())
}
