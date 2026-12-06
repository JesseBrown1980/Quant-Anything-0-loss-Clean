//! Exact extracted CenterColumn/BrownSlice core from P-NP 8ff8dfe5, blob 7636a50f3602d6707d9d2b46c69ff5d34130bb61.
//! Only dependencies adapted; unrelated Fischer navigation and BrownDelta omitted.
#![forbid(unsafe_code)]
use crate::sha256::hash_bytes;
const CELLS: usize = 27;
fn state_bytes(state: &[i64; CELLS]) -> Vec<u8> {
    let mut out = Vec::with_capacity(CELLS * 8);
    for value in state {
        out.extend_from_slice(&value.to_le_bytes());
    }
    out
}
fn state_sha(state: &[i64; CELLS]) -> String {
    hash_bytes(&state_bytes(state))
}
fn put_signed(value: i128, dst: &mut Vec<u8>) {
    // All values entering this encoder are differences/sums of at most
    // three i64 values, hence no i128::MIN or overflow possibility.
    let mut word = if value < 0 {
        ((-value) as u128) * 2 - 1
    } else {
        (value as u128) * 2
    };
    while word >= 128 {
        dst.push(((word as u8) & 0x7f) | 0x80);
        word >>= 7;
    }
    dst.push(word as u8);
}
fn get_signed(src: &[u8], cursor: &mut usize) -> Result<i128, &'static str> {
    let mut word = 0_u128;
    let mut shift = 0_u32;
    for byte_number in 0..19 {
        let byte = *src.get(*cursor).ok_or("truncated signed field")?;
        *cursor += 1;
        let part = u128::from(byte & 0x7f);
        if part > (u128::MAX >> shift) {
            return Err("signed field overflow");
        }
        word |= part << shift;
        if byte & 0x80 == 0 {
            if byte_number > 0 && part == 0 {
                return Err("noncanonical signed field");
            }
            let magnitude = i128::try_from(word >> 1)
                .map_err(|_| "signed magnitude overflow")?;
            return Ok(if word & 1 == 0 { magnitude } else { -magnitude - 1 });
        }
        shift += 7;
        if shift >= 128 {
            return Err("signed field too wide");
        }
    }
    Err("signed field exceeds 19 bytes")
}

/// One 2D shadow column: center = floor((a+b+c)/3), remainder in 0..2,
/// and two signed separations. The third is the paid closure.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct CenterColumn {
    pub center: i128,
    pub remainder: u8,
    pub negative: i128,
    pub positive: i128,
}
impl CenterColumn {
    pub fn freeze([a, b, c]: [i64; 3]) -> Self {
        let sum = i128::from(a) + i128::from(b) + i128::from(c);
        let center = sum.div_euclid(3);
        Self {
            center,
            remainder: sum.rem_euclid(3) as u8,
            negative: i128::from(a) - center,
            positive: i128::from(b) - center,
        }
    }
    pub fn play(self) -> Result<[i64; 3], &'static str> {
        if self.remainder >= 3 {
            return Err("unpaid or invalid remainder");
        }
        let a = self.center.checked_add(self.negative).ok_or("center overflow")?;
        let b = self.center.checked_add(self.positive).ok_or("center overflow")?;
        let c = self.center.checked_add(i128::from(self.remainder))
            .and_then(|n| n.checked_sub(self.negative))
            .and_then(|n| n.checked_sub(self.positive))
            .ok_or("unpaid closure overflow")?;
        let triple = [
            i64::try_from(a).map_err(|_| "first value outside i64")?,
            i64::try_from(b).map_err(|_| "second value outside i64")?,
            i64::try_from(c).map_err(|_| "third value outside i64")?,
        ];
        if Self::freeze(triple) != self {
            return Err("noncanonical center/closure");
        }
        Ok(triple)
    }
}

/// A self-contained frozen slice. The physical binary record includes a
/// version, nine paid center/separation/remainder records and full SHA-256.
/// It does not secretly retain a raw 27-cell copy.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct BrownSlice {
    bytes: Vec<u8>,
}
impl BrownSlice {
    pub fn freeze(state: &[i64; CELLS]) -> Self {
        let mut bytes = vec![1_u8];
        for column in 0..9 {
            let triple = [state[column], state[column + 9], state[column + 18]];
            let code = CenterColumn::freeze(triple);
            put_signed(code.center, &mut bytes);
            put_signed(code.negative, &mut bytes);
            put_signed(code.positive, &mut bytes);
            bytes.push(code.remainder);
        }
        bytes.extend_from_slice(state_sha(state).as_bytes());
        Self { bytes }
    }
    pub fn load(bytes: Vec<u8>) -> Result<Self, &'static str> {
        let slice = Self { bytes };
        slice.play()?;
        Ok(slice)
    }
    pub fn serialized(&self) -> &[u8] {
        &self.bytes
    }
    pub fn paid_bytes(&self) -> usize {
        self.bytes.len()
    }
    pub fn play(&self) -> Result<[i64; CELLS], &'static str> {
        if self.bytes.first() != Some(&1) {
            return Err("wrong Brown Ledger slice version");
        }
        let mut cursor = 1_usize;
        let mut state = [0_i64; CELLS];
        for column in 0..9 {
            let center = get_signed(&self.bytes, &mut cursor)?;
            let negative = get_signed(&self.bytes, &mut cursor)?;
            let positive = get_signed(&self.bytes, &mut cursor)?;
            let remainder = *self.bytes.get(cursor).ok_or("missing closure remainder")?;
            cursor += 1;
            let restored = CenterColumn { center, remainder, negative, positive }.play()?;
            for (z, value) in restored.into_iter().enumerate() {
                state[column + 9 * z] = value;
            }
        }
        if self.bytes.len() != cursor + 64
            || self.bytes[cursor..] != state_sha(&state).as_bytes()[..]
        {
            return Err("frozen slice identity or length rejected");
        }
        Ok(state)
    }
}
