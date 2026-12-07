//! CIPC69 experimental serial nesting of CIPC68 glyph codecs.
//! Each stage reconstructs its predecessor and checks length and SHA-256.
//! SHA-256 implementation copied from rust/src/main.rs blob c836e8f0fc478d641c9fee00f38b5be6d5ba20c4.
use super::{candidates, coded, invalid, need, unpack, FLOORS, FRAME};
use std::io::{self, Read, Write};
const MAGIC: &[u8; 8] = b"OMGN6901";
const META: usize = 4 * (1 + 4 + 64);
const K256: [u32; 64] = [
    0x428a_2f98, 0x7137_4491, 0xb5c0_fbcf, 0xe9b5_dba5, 0x3956_c25b, 0x59f1_11f1, 0x923f_82a4, 0xab1c_5ed5, 0xd807_aa98, 0x1283_5b01, 0x2431_85be, 0x550c_7dc3, 0x72be_5d74, 0x80de_b1fe,
    0x9bdc_06a7, 0xc19b_f174, 0xe49b_69c1, 0xefbe_4786, 0x0fc1_9dc6, 0x240c_a1cc, 0x2de9_2c6f, 0x4a74_84aa, 0x5cb0_a9dc, 0x76f9_88da, 0x983e_5152, 0xa831_c66d, 0xb003_27c8, 0xbf59_7fc7,
    0xc6e0_0bf3, 0xd5a7_9147, 0x06ca_6351, 0x1429_2967, 0x27b7_0a85, 0x2e1b_2138, 0x4d2c_6dfc, 0x5338_0d13, 0x650a_7354, 0x766a_0abb, 0x81c2_c92e, 0x9272_2c85, 0xa2bf_e8a1, 0xa81a_664b,
    0xc24b_8b70, 0xc76c_51a3, 0xd192_e819, 0xd699_0624, 0xf40e_3585, 0x106a_a070, 0x19a4_c116, 0x1e37_6c08, 0x2748_774c, 0x34b0_bcb5, 0x391c_0cb3, 0x4ed8_aa4a, 0x5b9c_ca4f, 0x682e_6ff3,
    0x748f_82ee, 0x78a5_636f, 0x84c8_7814, 0x8cc7_0208, 0x90be_fffa, 0xa450_6ceb, 0xbef9_a3f7, 0xc671_78f2,
];

struct Sha256 {
    h: [u32; 8],
    buf: Vec<u8>,
    len: u64,
}

impl Sha256 {
    fn new() -> Self {
        Sha256 { h: [0x6a09_e667, 0xbb67_ae85, 0x3c6e_f372, 0xa54f_f53a, 0x510e_527f, 0x9b05_688c, 0x1f83_d9ab, 0x5be0_cd19], buf: Vec::with_capacity(128), len: 0 }
    }
    fn block(h: &mut [u32; 8], b: &[u8]) {
        let mut w = [0u32; 64];
        for (i, c) in b.chunks_exact(4).enumerate() {
            w[i] = u32::from_be_bytes([c[0], c[1], c[2], c[3]]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16].wrapping_add(s0).wrapping_add(w[i - 7]).wrapping_add(s1);
        }
        let mut v = *h;
        for i in 0..64 {
            let s1 = v[4].rotate_right(6) ^ v[4].rotate_right(11) ^ v[4].rotate_right(25);
            let ch = (v[4] & v[5]) ^ (!v[4] & v[6]);
            let t1 = v[7].wrapping_add(s1).wrapping_add(ch).wrapping_add(K256[i]).wrapping_add(w[i]);
            let s0 = v[0].rotate_right(2) ^ v[0].rotate_right(13) ^ v[0].rotate_right(22);
            let maj = (v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]);
            let t2 = s0.wrapping_add(maj);
            v = [t1.wrapping_add(t2), v[0], v[1], v[2], v[3].wrapping_add(t1), v[4], v[5], v[6]];
        }
        for (x, y) in h.iter_mut().zip(v) {
            *x = x.wrapping_add(y);
        }
    }
    fn update(&mut self, data: &[u8]) {
        self.len += data.len() as u64;
        self.buf.extend_from_slice(data);
        let whole = self.buf.len() / 64 * 64;
        for b in self.buf[..whole].chunks_exact(64) {
            Self::block(&mut self.h, b);
        }
        self.buf.drain(..whole);
    }
    fn hex(mut self) -> String {
        let bits = self.len * 8;
        self.buf.push(0x80);
        while self.buf.len() % 64 != 56 {
            self.buf.push(0);
        }
        self.buf.extend_from_slice(&bits.to_be_bytes());
        let rest = std::mem::take(&mut self.buf);
        for b in rest.chunks_exact(64) {
            Self::block(&mut self.h, b);
        }
        let mut out = String::with_capacity(64);
        for x in self.h {
            out.push_str(&format!("{x:08x}"));
        }
        out
    }
}


fn digest(data: &[u8]) -> String {
    let mut h=Sha256::new();
    h.update(data);
    h.hex()
}
fn freeze(raw:&[u8])->io::Result<Vec<u8>> {
    need(!raw.is_empty() && raw.len()<=FRAME)?;
    let mut state=raw.to_vec();
    let mut result=Vec::new();
    for (i,&cap) in FLOORS.iter().enumerate() {
        let dict=candidates(&state);
        let p=coded(&state,&dict[..cap.min(dict.len())]);
        let mode=if p.len()<state.len() {(i+1) as u8} else {0};
        result.push(mode);
        result.extend_from_slice(&(state.len() as u32).to_le_bytes());
        result.extend_from_slice(digest(&state).as_bytes());
        if mode!=0 { state=p; }
    }
    result.extend(state);
    Ok(result)
}
fn play(packet:&[u8])->io::Result<Vec<u8>> {
    need(packet.len()>META && packet.len()<=FRAME+META)?;
    let mut state=packet[META..].to_vec();
    for i in (0..FLOORS.len()).rev() {
        let off=i*69;
        let mode=packet[off];
        need(mode==0 || usize::from(mode)==i+1)?;
        let n=u32::from_le_bytes(packet[off+1..off+5].try_into().map_err(|_|invalid())?) as usize;
        state=unpack(mode,&state,n)?;
        need(digest(&state).as_bytes()==&packet[off+5..off+69])?;
    }
    Ok(state)
}
pub(super) fn encode<R:Read,W:Write>(mut r:R,mut w:W)->io::Result<()> {
    w.write_all(MAGIC)?;
    let mut buf=vec![0;FRAME];
    let mut totals=[0u64;4];
    let mut active=[0u64;4];
    let mut frames=0u64;
    let mut paid=8u64;
    loop {
        let mut n=0;
        while n<FRAME {
            let k=r.read(&mut buf[n..])?;
            if k==0 {break;} n+=k;
        }
        if n==0 {break;}
        let p=freeze(&buf[..n])?;
        need(play(&p)?==buf[..n])?;
        for i in 0..4 {
            let off=i*69;
            active[i]+=u64::from(p[off]!=0);
            let next=if i==3 {p.len()-META} else {
                u32::from_le_bytes(p[off+70..off+74].try_into().map_err(|_|invalid())?) as usize
            };
            totals[i]+=next as u64;
        }
        frames+=1;
        paid+=4+p.len() as u64;
        w.write_all(&(p.len() as u32).to_le_bytes())?;
        w.write_all(&p)?;
    }
    w.flush()?;
    eprintln!("NEST|frames={frames}|f16384={}|f4096={}|f1024={}|f256={}|active16384={}|active4096={}|active1024={}|active256={}|wire_bytes={paid}",totals[0],totals[1],totals[2],totals[3],active[0],active[1],active[2],active[3]);
    Ok(())
}
pub(super) fn decode<R:Read,W:Write>(mut r:R,mut w:W)->io::Result<()> {
    let mut h=[0;8];r.read_exact(&mut h)?;need(&h==MAGIC)?;
    loop {
        let mut len=[0;4];
        if r.read(&mut len[..1])?==0 {break;}
        r.read_exact(&mut len[1..])?;
        let n=u32::from_le_bytes(len) as usize;
        need(n>META && n<=FRAME+META)?;
        let mut p=vec![0;n];r.read_exact(&mut p)?;
        w.write_all(&play(&p)?)?;
    }
    w.flush()
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn sha_vector() {
        assert_eq!(digest(b"abc"),"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    }
    #[test] fn exact_and_negative() {
        let raw=b"omega OMEGA Omega aLpHa \xff\0 alpha ALPHA Alpha ".repeat(100);
        let p=freeze(&raw).unwrap(); assert_eq!(play(&p).unwrap(),raw);
        for i in 0..4 {
            let mut corrupt=p.clone(); corrupt[i*69+5]^=1;
            assert!(play(&corrupt).is_err());
        }
        let mut wrong=p.clone(); wrong[69]=4; assert!(play(&wrong).is_err());
        assert!(play(&p[..p.len()-1]).is_err());
    }
    #[test] fn raw_controls() {
        let r:Vec<u8>=(0..=255).collect();
        let p=freeze(&r).unwrap(); assert_eq!(play(&p).unwrap(),r);
        let raw:Vec<u8>=(128..=255).collect();
        let p=freeze(&raw).unwrap(); assert_eq!(play(&p).unwrap(),raw);
        assert_eq!(p.len(),raw.len()+META);
    }
    #[test] fn stream() {
        let raw=b"omega OMEGA Omega \0".repeat(FRAME/16);
        let mut p=Vec::new();encode(raw.as_slice(),&mut p).unwrap();
        let mut out=Vec::new();decode(p.as_slice(),&mut out).unwrap();assert_eq!(raw,out);
        assert!(decode(&p[..p.len()-1],Vec::new()).is_err());
    }
}
