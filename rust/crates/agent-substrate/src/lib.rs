//! Native SIMD-Accelerated Continuous Neuro-Symbolic Substrate
//! Provides sub-microsecond Neural ODE continuous simulation,
//! differentiable symbolic barrier projection, and non-catastrophic
//! fast-weight synaptic plasticity via Orthogonal Weights Modification (OWM).

pub mod neural_ode;
pub mod barrier_projection;
pub mod fast_plasticity;
pub mod poincare;
pub mod ffi;

pub use neural_ode::ContinuousWorldModel;
pub use barrier_projection::{SafeProjectionResult, SymbolicConstraintProjector};
pub use fast_plasticity::DualWeightPlasticityEngine;
pub use poincare::{PoincareVector, HYPERBOLIC_DIM};
