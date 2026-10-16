pub mod omega_equation;
pub mod strange_loop;

pub use omega_equation::{GenesisEngine, UniversalConstants, UniverseState};
pub use strange_loop::{FeedbackLoop, StrangeLoopKernel};

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_omega_equation_positive_growth() {
        let constants = UniversalConstants {
            security_constant: 0.5,
            energy_conversion_rate: 1.0,
            max_entropy_threshold: 0.9,
        };
        let engine = GenesisEngine::new(constants);

        let state = UniverseState {
            intelligence_gradient: 20.0,
            energy_flux: 5.0,
            economic_velocity: 4.0,
            entropy_level: 0.1,
            timestamp: 1000,
        };

        // delta_omega = 20 + (5 * 4 * 1.0) - (0.5 * 0.1) = 20 + 20 - 0.05 = 39.95
        let delta = engine.calculate_genesis_state(&state);
        assert!((delta - 39.95).abs() < 1e-4);

        let health = engine.get_universe_health();
        assert!((health - 39.95).abs() < 1e-3);
    }

    #[tokio::test]
    async fn test_strange_loop_convergence() {
        let kernel = StrangeLoopKernel::new(0.01);
        let reality_target = 10.0;

        // Run 25 cycles; observer should converge toward reality_target
        for _ in 0..25 {
            kernel.execute_cycle(reality_target).await;
        }

        let state = kernel.get_model_state().await;
        // Should have converged from 0.0 to near 10.0
        assert!(state > 9.0, "Model state {} should be > 9.0 after 25 iterations", state);
    }
}
