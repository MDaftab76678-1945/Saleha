//! Continuous Latent World Model via Neural Ordinary Differential Equations (Neural ODE).
//! Integrates continuous dynamics: dz/dt = f_theta(z(t), u(t))
//! and optimizes action trajectories via gradient descent on continuous energy manifolds.

pub struct ContinuousWorldModel {
    pub latent_dim: usize,
    pub action_dim: usize,
    pub dt: f32,
    // Dynamics weights
    w_z: Vec<f32>, // latent_dim x latent_dim (row-major)
    w_u: Vec<f32>, // latent_dim x action_dim (row-major)
}

impl ContinuousWorldModel {
    pub fn new(latent_dim: usize, action_dim: usize, dt: f32) -> Self {
        let mut w_z = vec![0.0; latent_dim * latent_dim];
        for i in 0..latent_dim {
            // Stable contraction attractor along diagonals
            w_z[i * latent_dim + i] = -0.5;
        }

        let mut w_u = vec![0.0; latent_dim * action_dim];
        for i in 0..latent_dim {
            let j = i % action_dim;
            w_u[i * action_dim + j] = 0.2;
        }

        Self {
            latent_dim,
            action_dim,
            dt,
            w_z,
            w_u,
        }
    }

    /// Evaluates vector field dz/dt = tanh(W_z * z + W_u * u)
    #[inline]
    pub fn dynamics(&self, z: &[f32], u: &[f32], out_dz: &mut [f32]) {
        let d = self.latent_dim;
        let m = self.action_dim;

        for i in 0..d {
            let mut sum = 0.0;
            let row_offset_z = i * d;
            for j in 0..d {
                sum += self.w_z[row_offset_z + j] * z[j];
            }

            let row_offset_u = i * m;
            for j in 0..m {
                sum += self.w_u[row_offset_u + j] * u[j];
            }

            out_dz[i] = sum.tanh();
        }
    }

    /// 4th-Order Runge-Kutta (RK4) integration step.
    /// z_{t+h} = z_t + (h/6) * (k1 + 2*k2 + 2*k3 + k4)
    pub fn rk4_step(&self, z: &[f32], u: &[f32], dt: f32, out_next_z: &mut [f32]) {
        let d = self.latent_dim;

        let mut k1 = vec![0.0; d];
        let mut k2 = vec![0.0; d];
        let mut k3 = vec![0.0; d];
        let mut k4 = vec![0.0; d];
        let mut temp = vec![0.0; d];

        // k1 = f(z, u)
        self.dynamics(z, u, &mut k1);

        // k2 = f(z + 0.5*dt*k1, u)
        for i in 0..d {
            temp[i] = z[i] + 0.5 * dt * k1[i];
        }
        self.dynamics(&temp, u, &mut k2);

        // k3 = f(z + 0.5*dt*k2, u)
        for i in 0..d {
            temp[i] = z[i] + 0.5 * dt * k2[i];
        }
        self.dynamics(&temp, u, &mut k3);

        // k4 = f(z + dt*k3, u)
        for i in 0..d {
            temp[i] = z[i] + dt * k3[i];
        }
        self.dynamics(&temp, u, &mut k4);

        // Combine
        let h6 = dt / 6.0;
        for i in 0..d {
            out_next_z[i] = z[i] + h6 * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i]);
        }
    }

    /// Simulates continuous trajectory over H steps.
    pub fn rollout_trajectory(&self, z_init: &[f32], u: &[f32], horizon: usize) -> Vec<f32> {
        let d = self.latent_dim;
        let mut current = z_init.to_vec();
        let mut next_z = vec![0.0; d];

        for _ in 0..horizon {
            self.rk4_step(&current, u, self.dt, &mut next_z);
            current.copy_from_slice(&next_z);
        }

        current
    }

    /// Energy-Based Action Trajectory Optimization:
    /// Finds optimal continuous control vector u* via continuous gradient descent on energy:
    /// E(u) = ||z(t+H) - z_goal||^2 + lambda * ||u||^2
    pub fn optimize_action_energy(
        &self,
        z_init: &[f32],
        z_goal: &[f32],
        horizon: usize,
        steps: usize,
        lr: f32,
        action_reg: f32,
    ) -> (Vec<f32>, f32) {
        let m = self.action_dim;
        let mut action = vec![0.0; m];
        let mut best_action = action.clone();
        let mut best_energy = f32::INFINITY;

        for _ in 0..steps {
            let z_final = self.rollout_trajectory(z_init, &action, horizon);
            let mut goal_dist_sq = 0.0;
            for i in 0..self.latent_dim {
                let diff = z_final[i] - z_goal[i];
                goal_dist_sq += diff * diff;
            }

            let mut action_norm_sq = 0.0;
            for &a in &action {
                action_norm_sq += a * a;
            }

            let energy = goal_dist_sq + action_reg * action_norm_sq;
            if energy < best_energy {
                best_energy = energy;
                best_action = action.clone();
            }

            // Numerical gradient with respect to control action
            let eps = 1e-4;
            let mut grad = vec![0.0; m];
            for j in 0..m {
                let mut perturbed = action.clone();
                perturbed[j] += eps;
                let pert_z_final = self.rollout_trajectory(z_init, &perturbed, horizon);

                let mut p_goal_sq = 0.0;
                for i in 0..self.latent_dim {
                    let diff = pert_z_final[i] - z_goal[i];
                    p_goal_sq += diff * diff;
                }
                let mut p_act_sq = 0.0;
                for &a in &perturbed {
                    p_act_sq += a * a;
                }
                let pert_energy = p_goal_sq + action_reg * p_act_sq;
                grad[j] = (pert_energy - energy) / eps;
            }

            for j in 0..m {
                action[j] -= lr * grad[j];
            }
        }

        (best_action, best_energy)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_continuous_rk4_convergence() {
        let model = ContinuousWorldModel::new(4, 2, 0.01);
        let z_0 = vec![1.0, 0.5, -0.5, 0.2];
        let z_goal = vec![0.0, 0.0, 0.0, 0.0];

        let (u_opt, energy) = model.optimize_action_energy(&z_0, &z_goal, 10, 20, 0.08, 0.01);
        let z_final = model.rollout_trajectory(&z_0, &u_opt, 10);

        let initial_dist: f32 = z_0.iter().map(|x| x * x).sum::<f32>().sqrt();
        let final_dist: f32 = z_final.iter().map(|x| x * x).sum::<f32>().sqrt();

        assert!(
            final_dist < initial_dist,
            "Final distance ({}) must be less than initial distance ({})",
            final_dist,
            initial_dist
        );
        assert!(energy < 2.0);
    }
}
