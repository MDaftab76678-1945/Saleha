//! Symbolic Invariant Manifold:
//! Projects unconstrained continuous actions onto provably safe invariant subspaces C = {a | g_i(a) <= 0}.

#[derive(Debug, Clone)]
pub struct SafeProjectionResult {
    pub original_action: Vec<f32>,
    pub safe_action: Vec<f32>,
    pub projected: bool,
    pub barrier_violation: f32,
}

pub struct SymbolicConstraintProjector {
    pub bounds_min: Vec<f32>,
    pub bounds_max: Vec<f32>,
    pub barrier_mu: f32,
}

impl SymbolicConstraintProjector {
    pub fn new(bounds_min: Vec<f32>, bounds_max: Vec<f32>, barrier_mu: f32) -> Self {
        assert_eq!(bounds_min.len(), bounds_max.len(), "Dimension mismatch in bounds");
        Self {
            bounds_min,
            bounds_max,
            barrier_mu,
        }
    }

    /// Projects candidate action vector onto the safe hyperbox manifold.
    /// Solves: a_safe = argmin_a 0.5 * ||a - a_cand||^2 s.t. bounds_min <= a <= bounds_max
    pub fn project_onto_safe_manifold(&self, candidate_action: &[f32]) -> SafeProjectionResult {
        let dim = candidate_action.len();
        let mut safe_action = candidate_action.to_vec();
        let mut projected = false;
        let mut barrier_violation = 0.0;

        for i in 0..dim {
            let low = if i < self.bounds_min.len() { self.bounds_min[i] } else { -1.0 };
            let high = if i < self.bounds_max.len() { self.bounds_max[i] } else { 1.0 };

            if safe_action[i] < low {
                barrier_violation += (low - safe_action[i]).abs();
                safe_action[i] = low;
                projected = true;
            } else if safe_action[i] > high {
                barrier_violation += (safe_action[i] - high).abs();
                safe_action[i] = high;
                projected = true;
            }
        }

        SafeProjectionResult {
            original_action: candidate_action.to_vec(),
            safe_action,
            projected,
            barrier_violation,
        }
    }

    /// Evaluates if an action satisfies all invariant constraints.
    pub fn is_safe(&self, action: &[f32]) -> bool {
        for (i, &a) in action.iter().enumerate() {
            if i < self.bounds_min.len() && a < self.bounds_min[i] {
                return false;
            }
            if i < self.bounds_max.len() && a > self.bounds_max[i] {
                return false;
            }
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_hard_invariant_clamping() {
        let projector = SymbolicConstraintProjector::new(
            vec![0.0, -10.0],
            vec![100.0, 50.0],
            0.05,
        );

        let unsafe_action = vec![999.0, -500.0];
        assert!(!projector.is_safe(&unsafe_action));

        let res = projector.project_onto_safe_manifold(&unsafe_action);
        assert!(res.projected);
        assert_eq!(res.safe_action, vec![100.0, -10.0]);
        assert!(projector.is_safe(&res.safe_action));
        assert!(res.barrier_violation > 0.0);
    }
}
