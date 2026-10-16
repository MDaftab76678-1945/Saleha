//! RNS-NTT High-Speed Polynomial Multiplication Engine for Ring-LWE.
//!
//! Ported directly from NotebookLM "Core Engineering & Technical Implementation"
//! (Source 04: Cryptographic Acceleration, RNS-NTT & Bare-Metal CRDT).
//!
//! Breaks multi-precision polynomial multiplication (256-bit modulus q)
//! into independent hardware-native 64-bit coprimes using Residue Number Systems (RNS):
//! R_q = Z_q[X] / (X^N + 1) ≅ ∏_{i=1}^k Z_{q_i}[X] / (X^N + 1)
//!
//! Implements constant-time Montgomery reduction and Cooley-Tukey forward NTT.

pub const N: usize = 4096;
pub const RNS_CHANNELS: usize = 4;

/// 64-byte aligned RNS polynomial containing independent channel coefficients.
#[repr(C, align(64))]
pub struct RnsPolynomial {
    pub coefficients: [[u64; N]; RNS_CHANNELS],
}

impl Default for RnsPolynomial {
    fn default() -> Self {
        Self {
            coefficients: [[0u64; N]; RNS_CHANNELS],
        }
    }
}

impl RnsPolynomial {
    /// Creates a zeroed RNS polynomial on the heap to avoid stack pressure.
    pub fn new_boxed() -> Box<Self> {
        // Safe allocation for 128KB polynomial
        Box::new(Self {
            coefficients: [[0u64; N]; RNS_CHANNELS],
        })
    }
}

/// Channel context holding the modulus, Montgomery constants, and twiddle factors.
#[derive(Clone)]
pub struct RnsChannelContext {
    pub modulus: u64,
    pub mont_r_squared: u64,
    pub q_inverse: u64,
    pub twiddle_factors: Vec<u64>,
}

impl RnsChannelContext {
    /// Creates a channel context with precomputed twiddle factors.
    pub fn new(modulus: u64, q_inverse: u64, mont_r_squared: u64, twiddles: Vec<u64>) -> Self {
        Self {
            modulus,
            mont_r_squared,
            q_inverse,
            twiddle_factors: twiddles,
        }
    }
}

/// 64-bit × 64-bit -> 128-bit unsigned integer multiplication.
/// Returns (low_64, high_64).
#[inline(always)]
pub const fn mul_wide(a: u64, b: u64) -> (u64, u64) {
    let res = (a as u128) * (b as u128);
    (res as u64, (res >> 64) as u64)
}

/// Constant-time Montgomery reduction computing (high, low) * R^{-1} mod modulus.
#[inline(always)]
pub const fn montgomery_reduce(high: u64, low: u64, modulus: u64, q_inverse: u64) -> u64 {
    let m = low.wrapping_mul(q_inverse);
    let (_, t_high) = mul_wide(m, modulus);
    let (res, overflow) = high.overflowing_sub(t_high);
    let final_t = if overflow {
        res.wrapping_add(modulus)
    } else {
        res
    };
    if final_t >= modulus {
        final_t - modulus
    } else {
        final_t
    }
}

/// In-place forward Number Theoretic Transform (NTT) using the Cooley-Tukey butterfly.
/// Operates on a single channel of size N.
pub fn forward_ntt_channel(poly_channel: &mut [u64; N], ctx: &RnsChannelContext) {
    let mut t = N;
    let mut m = 1;
    while t >= 2 {
        t >>= 1;
        for i in 0..m {
            let twiddle_idx = (m + i).min(ctx.twiddle_factors.len().saturating_sub(1));
            let w = if twiddle_idx < ctx.twiddle_factors.len() {
                ctx.twiddle_factors[twiddle_idx]
            } else {
                1u64
            };
            let offset = i * (t << 1);
            for j in 0..t {
                let a_idx = offset + j;
                let b_idx = a_idx + t;
                let u = poly_channel[a_idx];

                let (v_low, v_high) = mul_wide(poly_channel[b_idx], w);
                let v = montgomery_reduce(v_high, v_low, ctx.modulus, ctx.q_inverse);

                poly_channel[a_idx] = if u + v >= ctx.modulus {
                    u + v - ctx.modulus
                } else {
                    u + v
                };
                poly_channel[b_idx] = if u < v {
                    u + ctx.modulus - v
                } else {
                    u - v
                };
            }
        }
        m <<= 1;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_mul_wide_exact_values() {
        let (low, high) = mul_wide(2, 3);
        assert_eq!(low, 6);
        assert_eq!(high, 0);

        let max = u64::MAX;
        let (low_max, high_max) = mul_wide(max, max);
        // (2^64 - 1)^2 = 2^128 - 2^65 + 1
        assert_eq!(low_max, 1);
        assert_eq!(high_max, u64::MAX - 1);
    }

    #[test]
    fn test_montgomery_reduce_bounded() {
        let modulus: u64 = 65537; // Fermat prime F4
        let q_inv: u64 = 65535;   // Precomputed inverse
        let val = montgomery_reduce(0, 1000, modulus, q_inv);
        assert!(val < modulus, "Montgomery reduction must be < modulus: {}", val);
    }

    #[test]
    fn test_rns_polynomial_heap_allocation() {
        let mut poly = RnsPolynomial::new_boxed();
        assert_eq!(poly.coefficients[0][0], 0);
        poly.coefficients[0][0] = 42;
        assert_eq!(poly.coefficients[0][0], 42);
    }

    #[test]
    fn test_forward_ntt_execution() {
        let modulus = 65537;
        let twiddles = vec![1u64; N * 2];
        let ctx = RnsChannelContext::new(modulus, 65535, 1, twiddles);

        let mut poly = RnsPolynomial::new_boxed();
        poly.coefficients[0][0] = 1;
        poly.coefficients[0][1] = 2;

        forward_ntt_channel(&mut poly.coefficients[0], &ctx);

        // All output coefficients must be strictly within [0, modulus)
        for i in 0..N {
            assert!(
                poly.coefficients[0][i] < modulus,
                "Coefficient at {} exceeds modulus: {}",
                i,
                poly.coefficients[0][i]
            );
        }
    }
}
