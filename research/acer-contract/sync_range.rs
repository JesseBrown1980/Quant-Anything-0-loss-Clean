// Included in a source-pinned copy of original room codec, so Enc/Dec
// remain unchanged. Adaptive states never enter the stored archive.
pub struct OnlineEnc(Enc);
impl OnlineEnc{
 pub fn new()->Self{Self(Enc::new())}
 pub fn bit(&mut self,p:u16,b:u8){self.0.bit(p,b)}
 pub fn finish(self)->Vec<u8>{self.0.finish()}
}
pub struct OnlineDec<'a>(Dec<'a>);
impl<'a> OnlineDec<'a>{
 pub fn new(b:&'a[u8])->Self{Self(Dec::new(b))}
 pub fn bit(&mut self,p:u16)->u8{self.0.bit(p) as u8}
}
