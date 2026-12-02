// Freeze only the reusable glyph functions, not the source or learned probability
// tables. The export is exactly the existing 3,080-byte ACERGM01 format.
// Appended to the previously verified growth learner with main renamed.
fn main()->io::Result<()>{
 let a=std::env::args().collect::<Vec<_>>();if a.len()!=4{return Err(bad());}
 let orig=std::fs::read(&a[1])?;let dict=GlyphDict::load(&a[1])?;
 let seed=std::fs::read(&a[2])?;
 if seed.len()!=65520*16{return Err(bad());}
 let mut g=Growth::new(dict,true);
 // Probability state does not feed Growth.observe. The exact same sequence
 // of token observations suffices to regenerate its dictionary state.
 for _ in 0..9{
  for frame in seed.chunks(W){let tokens=g.dict.tokenize(frame);g.observe(&tokens);}
 }
 assert_eq!(g.dict.exp.len(),1024);
 assert_eq!(g.promotions.len(),512);
 let observed=g.hash();
 let mut bank=orig[..8+256*4].to_vec();
 for &(x,y) in &g.promotions{bank.extend(x.to_le_bytes());bank.extend(y.to_le_bytes());}
 assert_eq!(bank.len(),3080);
 std::fs::write(&a[3],&bank)?;
 // Reimport with the already verified decoder's dictionary reader.
 let mut check=GlyphDict::load(&a[3])?;
 assert_eq!(check.exp,g.dict.exp);assert_eq!(check.pairs,g.dict.pairs);
 for frame in seed.chunks(W){assert_eq!(check.tokenize(frame),g.dict.tokenize(frame));}
 println!("FROZEN_GLYPH_BANK|rounds=9|source_seed_bytes={}|source_seed_sha256={}|growth_dictionary_state_sha256={observed}|glyphs=1024|retained_original_merges=256|new_merges=512|bank_bytes={}|bank_sha256={}|probability_state=NOT_EXPORTED|decoder_seed_bytes=0",
 seed.len(),sha256(&seed).hex(),bank.len(),sha256(&bank).hex());
 Ok(())
}
