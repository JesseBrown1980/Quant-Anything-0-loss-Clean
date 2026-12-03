#![forbid(unsafe_code)]
// Verify persisted research ledgers with the original HBP crate.
use std::io::{self,BufRead};
fn main()->io::Result<()>{
 let rows=io::stdin().lock().lines().collect::<io::Result<Vec<_>>>()?;
 assert!(hbp::verify_chain(&rows),"invalid HBP chain");
 for r in &rows{
  let body=r.split("|prev_event_hash=").next().unwrap();
  let(tag,fields)=hbp::parse_row(body);
  assert!(matches!(tag.as_str(),"WR_TRIAL"|"WR_FREEZE"));
  assert!(fields.iter().any(|(k,v)|k=="json"&&v=="0"));
 }
 println!("WHITE_ROOM_CHAIN|rows={}|original_hbp=PASS|json=0",rows.len());
 Ok(())
}
