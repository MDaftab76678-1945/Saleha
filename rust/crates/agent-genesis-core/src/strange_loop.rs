use std::sync::Arc;
use tokio::sync::RwLock;

/// The Core Feedback Mechanism (Minimizing Surprise/Free Energy)
#[derive(Debug, Clone)]
pub struct FeedbackLoop {
    pub current_surprise: f64, // The gap between Observer and Reality
    pub learning_rate: f64,
}

impl FeedbackLoop {
    pub fn calculate_error(&self, observer_model: &f64, reality_data: &f64) -> f64 {
        (reality_data - observer_model).abs() // The "Surprise" or Prediction Error
    }
}

/// THE STRANGE LOOP KERNEL
/// Combines Recursion, Active Inference Feedback, and Gödelian Incompleteness.
pub struct StrangeLoopKernel {
    pub observer_model: Arc<RwLock<f64>>, // Recursion: The model that updates itself
    pub feedback: FeedbackLoop,           // Feedback: The mechanism of error minimization
    pub incompleteness_factor: f64,       // Incompleteness: Non-zero entropy to prevent stagnation
}

impl StrangeLoopKernel {
    pub fn new(incompleteness_factor: f64) -> Self {
        Self {
            observer_model: Arc::new(RwLock::new(0.0)),
            feedback: FeedbackLoop {
                current_surprise: 1.0,
                learning_rate: 0.1,
            },
            incompleteness_factor,
        }
    }

    /// Executes one cycle of the Strange Loop:
    /// 1. Duality (Observer vs Reality)
    /// 2. Feedback (Surprise calculation)
    /// 3. Recursion (Self-model update)
    /// 4. Incompleteness (Evolution drive injection)
    pub async fn execute_cycle(&self, reality_input: f64) -> f64 {
        // 1. Duality: Compare Observer Model with Reality Input
        let mut model = self.observer_model.write().await;
        let surprise = self.feedback.calculate_error(&model, &reality_input);

        // 2. Feedback: Calculate correction step
        let correction = surprise * self.feedback.learning_rate;

        // 3. Recursion: Update internal observer state
        if reality_input >= *model {
            *model += correction;
        } else {
            *model -= correction;
        }

        // 4. Incompleteness: Non-stagnation drive
        surprise + self.incompleteness_factor
    }

    pub async fn get_model_state(&self) -> f64 {
        *self.observer_model.read().await
    }
}
