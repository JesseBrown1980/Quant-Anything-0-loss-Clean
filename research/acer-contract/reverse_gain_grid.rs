#![forbid(unsafe_code)]
// Integer-grid adapter to the recovered Acer public scorer contract.
// Not the internal G3 plane, not neural inference, not a compression predictor.
// Inputs are already authenticated/quantized scores in units of 1/10000.
const WEIGHTS: [u64; 7] = [30, 15, 10, 10, 10, 15, 10];
const SCALE: u64 = 10_000;

#[derive(Debug, PartialEq, Eq)]
struct Observation {
    composite: u64,
    reverse_risk: u64,
    promoted: bool,
    g3_present: bool,
    provenance_mask: u8,
}

fn observe(signals: [Option<u64>; 7]) -> Option<Observation> {
    let mut numerator = 0_u64;
    let mut denominator = 0_u64;
    let mut mask = 0_u8;
    for (i, (signal, weight)) in signals.iter().zip(WEIGHTS).enumerate() {
        if let Some(value) = signal {
            if *value > SCALE { return None; }
            numerator += value * weight;
            denominator += weight;
            mask |= 1_u8 << i;
        }
    }
    if denominator == 0 { return None; }
    // Explicit integer round-half-up convention. JavaScript floating-point
    // toFixed tie behavior is not claimed bit-identical.
    let composite = (numerator + denominator / 2) / denominator;
    let reverse_risk = SCALE - composite;
    Some(Observation {
        composite, reverse_risk,
        promoted: composite >= 7200 && reverse_risk <= 2800,
        g3_present: signals[4].is_some(),
        provenance_mask: mask,
    })
}

// Gate observations do not authorize retention. Exact playback plus positive
// fully charged savings do; missing G3 is never reported as G3 evidence.
fn retain(observation: &Observation, exact: bool, prior_bytes: u64,
          candidate_bytes: u64, authenticated_g3: bool) -> bool {
    observation.promoted && observation.g3_present && authenticated_g3
        && exact && candidate_bytes < prior_bytes
}

fn main() {
    let mut promoted_count = 0_u64;
    for value in 0..=SCALE {
        let r = observe([None,None,None,None,Some(value),None,None]).unwrap();
        assert_eq!(r.composite, value);
        assert_eq!(r.reverse_risk, SCALE-value);
        assert_eq!(r.promoted, value >= 7200);
        if r.promoted { promoted_count += 1; }
        assert!(!retain(&r,true,100,99,false));
        assert!(!retain(&r,false,100,99,true));
        assert!(!retain(&r,true,100,100,true));
        assert_eq!(retain(&r,true,100,99,true),r.promoted);
    }
    assert_eq!(promoted_count, 2801);
    // All nonempty availability masks with equal signals: normalization invariant.
    for mask in 1_u8..128 {
        let signals = std::array::from_fn(|i| if mask & (1_u8<<i) != 0 {Some(7200)} else {None});
        let r = observe(signals).unwrap();
        assert_eq!(r.composite,7200);
        assert_eq!(r.provenance_mask,mask);
        assert_eq!(r.g3_present,mask & 16 != 0);
        assert_eq!(retain(&r,true,100,99,true),r.g3_present);
    }
    let r = observe([Some(10000),Some(0),None,None,Some(7200),Some(8000),Some(5000)]).unwrap();
    assert_eq!(r.composite, 6775);
    assert_eq!(r.provenance_mask,115);
    assert!(!r.promoted);
    assert!(observe([None;7]).is_none());
    assert!(observe([Some(10001),None,None,None,None,None,None]).is_none());
    let fallback = observe([None,None,None,None,None,Some(9000),Some(9000)]).unwrap();
    assert!(fallback.promoted);
    assert!(!retain(&fallback,true,100,99,true));
    println!("ACER_G3_GRID|threshold_cases=10001|availability_masks=127|promotion_count=2801|fallback_not_g3=PASS|exact_gain_gate=PASS|scope=INTEGER_ADAPTER_SYNTHETIC_TEST|original_g3_inference=NOT_RUN");
}
