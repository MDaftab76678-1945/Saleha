//! Bare-Metal Poincaré Hyperbolic Mathematical Engine.
//!
//! Ported directly from NotebookLM "Core Engineering & Technical Implementation"
//! (Source 03: Non-Euclidean Hyperbolic & Poincaré Mathematical Engine).
//!
//! Implements the Poincaré Ball model with 64-byte cache-line aligned AVX-512 register vectors,
//! Möbius gyrovector addition, and fast polynomial geodesic distance approximation.

/// Exactly 16 float32 elements = 64 bytes = 1 CPU Cache Line / AVX-512 register lane
pub const HYPERBOLIC_DIM: usize = 16;

#[repr(C, align(64))]
#[derive(Copy, Clone, Debug, PartialEq)]
pub struct PoincareVector {
    pub coords: [f32; HYPERBOLIC_DIM],
}

impl Default for PoincareVector {
    fn default() -> Self {
        Self::zero()
    }
}

impl PoincareVector {
    pub const fn zero() -> Self {
        Self {
            coords: [0.0f32; HYPERBOLIC_DIM],
        }
    }

    pub fn from_slice(slice: &[f32]) -> Self {
        let mut coords = [0.0f32; HYPERBOLIC_DIM];
        let copy_len = slice.len().min(HYPERBOLIC_DIM);
        coords[..copy_len].copy_from_slice(&slice[..copy_len]);
        Self { coords }
    }

    #[inline(always)]
    pub fn dot(&self, other: &Self) -> f32 {
        let mut sum = 0.0f32;
        let mut i = 0;
        while i < HYPERBOLIC_DIM {
            sum += self.coords[i] * other.coords[i];
            i += 1;
        }
        sum
    }

    #[inline(always)]
    pub fn norm_squared(&self) -> f32 {
        self.dot(self)
    }

    #[inline(always)]
    pub fn norm(&self) -> f32 {
        sqrt_newton(self.norm_squared())
    }

    /// Möbius Gyrovector Addition:
    /// u ⊕ v = ((1 + 2<u,v> + ||v||^2)u + (1 - ||u||^2)v) / (1 + 2<u,v> + ||u||^2 * ||v||^2)
    #[inline(always)]
    pub fn mobius_add(&self, v: &Self) -> Self {
        let dot_uv = self.dot(v);
        let norm_u_sq = self.norm_squared();
        let norm_v_sq = v.norm_squared();

        let denominator = 1.0f32 + (2.0f32 * dot_uv) + (norm_u_sq * norm_v_sq);
        let inv_den = if denominator == 0.0f32 {
            1.0f32
        } else {
            1.0f32 / denominator
        };

        let alpha = 1.0f32 + (2.0f32 * dot_uv) + norm_v_sq;
        let beta = 1.0f32 - norm_u_sq;

        let mut out = Self::zero();
        let mut i = 0;
        while i < HYPERBOLIC_DIM {
            out.coords[i] = ((alpha * self.coords[i]) + (beta * v.coords[i])) * inv_den;
            i += 1;
        }
        out
    }

    /// Poincaré Geodesic Distance:
    /// d(u, v) = arcosh(1 + 2 * ||u - v||^2 / ((1 - ||u||^2)(1 - ||v||^2)))
    #[inline(always)]
    pub fn distance(&self, v: &Self) -> f32 {
        let norm_u_sq = self.norm_squared();
        let norm_v_sq = v.norm_squared();

        // Points must lie strictly inside the open unit ball (||x|| < 1)
        if norm_u_sq >= 1.0f32 || norm_v_sq >= 1.0f32 {
            return f32::INFINITY;
        }

        let mut diff_sq = 0.0f32;
        let mut i = 0;
        while i < HYPERBOLIC_DIM {
            let d = self.coords[i] - v.coords[i];
            diff_sq += d * d;
            i += 1;
        }

        let denom = (1.0f32 - norm_u_sq) * (1.0f32 - norm_v_sq);
        if denom <= 0.0f32 {
            return f32::INFINITY;
        }
        let alpha = 1.0f32 + (2.0f32 * diff_sq) / denom;

        let inner = (alpha * alpha) - 1.0f32;
        let sqrt_val = sqrt_newton(inner);
        ln_polynomial(alpha + sqrt_val)
    }
}

/// Fast square root via bit-hack seed followed by two Newton iterations.
#[inline(always)]
pub fn sqrt_newton(x: f32) -> f32 {
    if x <= 0.0f32 {
        return 0.0f32;
    }
    let mut i = x.to_bits();
    i = 0x1fbd1df5 + (i >> 1);
    let y0 = f32::from_bits(i);
    let y1 = 0.5f32 * (y0 + x / y0);
    0.5f32 * (y1 + x / y1)
}

/// Fast minimax polynomial approximation for natural logarithm.
#[inline(always)]
pub fn ln_polynomial(x: f32) -> f32 {
    if x <= 0.0f32 {
        return 0.0f32;
    }
    let bx = x.to_bits();
    let ex = (bx >> 23) as i32 - 127;
    let m = f32::from_bits((bx & 0x007FFFFF) | 0x3F800000);
    let p = -1.7417939 + (2.8212026 + (-1.4699568 + (0.44717955 - 0.056570851 * m) * m) * m) * m;
    0.69314718f32 * (ex as f32) + p
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_poincare_origin_distance() {
        let origin = PoincareVector::zero();
        let dist = origin.distance(&origin);
        assert!(dist.abs() < 1e-4, "Distance from origin to itself must be ~0, got {}", dist);
    }

    #[test]
    fn test_poincare_symmetry() {
        let mut u = PoincareVector::zero();
        let mut v = PoincareVector::zero();
        u.coords[0] = 0.3;
        u.coords[1] = -0.2;
        v.coords[0] = -0.1;
        v.coords[1] = 0.4;

        let d_uv = u.distance(&v);
        let d_vu = v.distance(&u);
        assert!((d_uv - d_vu).abs() < 1e-4, "d(u,v) = d(v,u) violated: {} vs {}", d_uv, d_vu);
    }

    #[test]
    fn test_poincare_boundary_enforcement() {
        let mut u = PoincareVector::zero();
        let mut v = PoincareVector::zero();
        u.coords[0] = 0.5;
        v.coords[0] = 1.05; // Outside unit disk!

        let dist = u.distance(&v);
        assert_eq!(dist, f32::INFINITY);
    }

    #[test]
    fn test_mobius_add_identity() {
        let mut u = PoincareVector::zero();
        u.coords[0] = 0.25;
        u.coords[1] = 0.5;
        let zero = PoincareVector::zero();

        let sum = u.mobius_add(&zero);
        for i in 0..HYPERBOLIC_DIM {
            assert!((sum.coords[i] - u.coords[i]).abs() < 1e-5);
        }
    }
}
