//! Dual-Weight Plasticity Engine via Orthogonal Weights Modification (OWM).
//! Decomposes weights: W_total = Theta_slow + W_fast
//! Projects fast updates onto the null-space of prior features: Delta W_fast * z_old = 0.

pub struct DualWeightPlasticityEngine {
    pub in_dim: usize,
    pub out_dim: usize,
    pub lr_fast: f32,
    pub theta_slow: Vec<f32>, // out_dim x in_dim
    pub w_fast: Vec<f32>,     // out_dim x in_dim
    pub p_null: Vec<f32>,     // in_dim x in_dim
}

impl DualWeightPlasticityEngine {
    pub fn new(in_dim: usize, out_dim: usize, lr_fast: f32) -> Self {
        let mut theta_slow = vec![0.0; out_dim * in_dim];
        for i in 0..out_dim {
            for j in 0..in_dim {
                if i == j {
                    theta_slow[i * in_dim + j] = 1.0;
                }
            }
        }

        let w_fast = vec![0.0; out_dim * in_dim];

        // Null space initialized to Identity: all directions available
        let mut p_null = vec![0.0; in_dim * in_dim];
        for i in 0..in_dim {
            p_null[i * in_dim + i] = 1.0;
        }

        Self {
            in_dim,
            out_dim,
            lr_fast,
            theta_slow,
            w_fast,
            p_null,
        }
    }

    /// Forward pass: y = (Theta_slow + W_fast) * z
    pub fn compute_forward(&self, z: &[f32], out_y: &mut [f32]) {
        let n = self.in_dim;
        let m = self.out_dim;

        for i in 0..m {
            let mut sum = 0.0;
            let offset = i * n;
            for j in 0..n {
                let w = self.theta_slow[offset + j] + self.w_fast[offset + j];
                sum += w * z[j];
            }
            out_y[i] = sum;
        }
    }

    /// Updates null-space projector:
    /// P_k = P_{k-1} - (P_{k-1} z z^T P_{k-1}) / (z^T P_{k-1} z)
    pub fn update_null_space_projector(&mut self, z: &[f32]) {
        let n = self.in_dim;
        let mut p_z = vec![0.0; n];

        // p_z = P * z
        for i in 0..n {
            let mut s = 0.0;
            let offset = i * n;
            for j in 0..n {
                s += self.p_null[offset + j] * z[j];
            }
            p_z[i] = s;
        }

        // norm_sq = z^T * p_z
        let mut norm_sq = 0.0;
        for i in 0..n {
            norm_sq += z[i] * p_z[i];
        }

        if norm_sq < 1e-9 {
            return;
        }

        // P -= (p_z * p_z^T) / norm_sq
        for i in 0..n {
            let offset = i * n;
            for j in 0..n {
                let delta = (p_z[i] * p_z[j]) / norm_sq;
                self.p_null[offset + j] -= delta;
            }
        }
    }

    /// Fast-weight mutation:
    /// Delta W_fast = eta * (surprise_grad) (z_t^T * P_null)
    pub fn update_fast_weights(&mut self, z_t: &[f32], surprise_gradient: &[f32]) -> f32 {
        let n = self.in_dim;
        let m = self.out_dim;

        // z_projected = P_null * z_t
        let mut z_projected = vec![0.0; n];
        for i in 0..n {
            let mut s = 0.0;
            let offset = i * n;
            for j in 0..n {
                s += self.p_null[offset + j] * z_t[j];
            }
            z_projected[i] = s;
        }

        let mut norm_proj_sq = 0.0;
        for &val in &z_projected {
            norm_proj_sq += val * val;
        }
        let norm_proj = norm_proj_sq.sqrt();

        if norm_proj < 1e-6 {
            return 0.0;
        }

        // Update W_fast
        for i in 0..m {
            let grad_i = if i < surprise_gradient.len() { surprise_gradient[i] } else { 0.0 };
            let offset = i * n;
            for j in 0..n {
                let dw = self.lr_fast * grad_i * z_projected[j];
                self.w_fast[offset + j] += dw;
            }
        }

        // Register z_t into historical null-space projector
        self.update_null_space_projector(z_t);
        norm_proj
    }

    /// Consolidates fast weights into structural slow weights and resets null space.
    pub fn sleep_wake_consolidation(&mut self, decay_fast: f32) {
        let n = self.in_dim;
        let m = self.out_dim;
        for i in 0..m {
            let offset = i * n;
            for j in 0..n {
                self.theta_slow[offset + j] += (1.0 - decay_fast) * self.w_fast[offset + j];
                self.w_fast[offset + j] *= decay_fast;
            }
        }
        for i in 0..n {
            for j in 0..n {
                self.p_null[i * n + j] = if i == j { 1.0 } else { 0.0 };
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_owm_mathematical_zero_forgetting_proof() {
        let mut engine = DualWeightPlasticityEngine::new(4, 4, 0.1);

        let z_old1 = vec![1.0, 0.0, 0.0, 0.0];
        let z_old2 = vec![0.0, 1.0, 0.0, 0.0];

        engine.update_null_space_projector(&z_old1);
        engine.update_null_space_projector(&z_old2);

        let mut out_old1_before = vec![0.0; 4];
        let mut out_old2_before = vec![0.0; 4];
        engine.compute_forward(&z_old1, &mut out_old1_before);
        engine.compute_forward(&z_old2, &mut out_old2_before);

        // Inject strong surprise gradient on novel state
        let z_novel = vec![0.0, 0.0, 1.0, 0.5];
        let surprise_gradient = vec![10.0, -25.0, 50.0, -100.0];
        engine.update_fast_weights(&z_novel, &surprise_gradient);

        let mut out_old1_after = vec![0.0; 4];
        let mut out_old2_after = vec![0.0; 4];
        engine.compute_forward(&z_old1, &mut out_old1_after);
        engine.compute_forward(&z_old2, &mut out_old2_after);

        for i in 0..4 {
            let delta1 = (out_old1_after[i] - out_old1_before[i]).abs();
            let delta2 = (out_old2_after[i] - out_old2_before[i]).abs();

            assert!(
                delta1 < 1e-6,
                "Catastrophic forgetting detected on z_old1 at idx {}: delta={}",
                i,
                delta1
            );
            assert!(
                delta2 < 1e-6,
                "Catastrophic forgetting detected on z_old2 at idx {}: delta={}",
                i,
                delta2
            );
        }
    }
}
