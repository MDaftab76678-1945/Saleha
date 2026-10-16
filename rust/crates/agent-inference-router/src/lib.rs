use pyo3::exceptions::PyKeyError;
use pyo3::prelude::*;
use pyo3::types::{PyAny, PyDict};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use thiserror::Error;

#[derive(Error, Debug)]
pub enum RouterError {
    #[error("Routing failed: {0}")]
    RoutingFailed(String),
    #[error("Node not found: {0}")]
    NodeNotFound(String),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InferenceRequest {
    pub task_id: String,
    pub prompt: String,
    pub complexity_score: f32,
    pub privacy_required: bool,
    pub max_budget_usd: f32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RouteDecision {
    pub target: String,
    pub node_id: Option<String>,
    pub estimated_latency_ms: f32,
    pub estimated_cost_usd: f32,
}

#[pyclass]
pub struct InferenceRouter {
    node_registry: HashMap<String, NodeMetrics>,
}

#[derive(Debug, Clone)]
pub struct NodeMetrics {
    pub peer_id: String,
    pub current_load: f32,
    pub avg_latency_ms: f32,
    pub cost_per_token: f32,
    pub supports_fhe: bool,
}

#[pymethods]
impl InferenceRouter {
    #[new]
    pub fn new() -> Self {
        Self {
            node_registry: HashMap::new(),
        }
    }

    pub fn register_node(
        &mut self,
        peer_id: &str,
        current_load: f32,
        avg_latency_ms: f32,
        cost_per_token: f32,
        supports_fhe: bool,
    ) {
        self.node_registry.insert(
            peer_id.to_string(),
            NodeMetrics {
                peer_id: peer_id.to_string(),
                current_load,
                avg_latency_ms,
                cost_per_token,
                supports_fhe,
            },
        );
    }

    /// Route one request supplied as a Python dict.
    pub fn route_request<'py>(
        &self,
        py: Python<'py>,
        request: &Bound<'py, PyDict>,
    ) -> PyResult<Bound<'py, PyDict>> {
        let need = |key: &str| -> PyResult<Bound<'py, PyAny>> {
            request.get_item(key)?.ok_or_else(|| {
                PyKeyError::new_err(format!("route_request: missing required key '{key}'"))
            })
        };

        let task_id: String = need("task_id")?.extract()?;
        let prompt: String = need("prompt")?.extract()?;
        let complexity_score: f32 = need("complexity_score")?.extract()?;
        let privacy_required: bool = need("privacy_required")?.extract()?;
        let max_budget_usd: f32 = need("max_budget_usd")?.extract()?;

        let decision = self.route_internal(
            task_id,
            prompt,
            complexity_score,
            privacy_required,
            max_budget_usd,
        );

        let result = PyDict::new(py);
        result.set_item("target", decision.target)?;
        result.set_item("node_id", decision.node_id)?;
        result.set_item("estimated_latency_ms", decision.estimated_latency_ms)?;
        result.set_item("estimated_cost_usd", decision.estimated_cost_usd)?;
        Ok(result)
    }

    pub fn get_node_count(&self) -> usize {
        self.node_registry.len()
    }
}

impl InferenceRouter {
    pub fn route_internal(
        &self,
        _task_id: String,
        prompt: String,
        complexity_score: f32,
        privacy_required: bool,
        _max_budget_usd: f32,
    ) -> RouteDecision {
        if privacy_required {
            return self.route_to_secure_node(&prompt);
        }

        if complexity_score < 0.4 {
            RouteDecision {
                target: "Local-Llama-3".to_string(),
                node_id: None,
                estimated_latency_ms: 50.0,
                estimated_cost_usd: 0.0,
            }
        } else if complexity_score > 0.8 {
            RouteDecision {
                target: "GPT-4-Turbo".to_string(),
                node_id: Some("openai".to_string()),
                estimated_latency_ms: 1500.0,
                estimated_cost_usd: 0.05,
            }
        } else {
            self.route_to_decentralized(&prompt)
        }
    }

    fn estimated_tokens(prompt: &str) -> f32 {
        (prompt.len() as f32 / 4.0).max(1.0)
    }

    fn route_to_secure_node(&self, prompt: &str) -> RouteDecision {
        let best_node = self.node_registry
            .values()
            .filter(|n| n.supports_fhe && n.current_load < 0.8)
            .min_by(|a, b| a.current_load.partial_cmp(&b.current_load).unwrap_or(std::cmp::Ordering::Equal));

        match best_node {
            Some(node) => RouteDecision {
                target: "Decentralized-FHE".to_string(),
                node_id: Some(node.peer_id.clone()),
                estimated_latency_ms: node.avg_latency_ms,
                estimated_cost_usd: node.cost_per_token * Self::estimated_tokens(prompt),
            },
            None => RouteDecision {
                target: "GPT-4-Turbo".to_string(),
                node_id: Some("openai".to_string()),
                estimated_latency_ms: 1500.0,
                estimated_cost_usd: 0.05,
            },
        }
    }

    fn route_to_decentralized(&self, prompt: &str) -> RouteDecision {
        let best_node = self.node_registry
            .values()
            .filter(|n| n.current_load < 0.9)
            .min_by(|a, b| a.avg_latency_ms.partial_cmp(&b.avg_latency_ms).unwrap_or(std::cmp::Ordering::Equal));

        match best_node {
            Some(node) => RouteDecision {
                target: "Decentralized-GPU".to_string(),
                node_id: Some(node.peer_id.clone()),
                estimated_latency_ms: node.avg_latency_ms,
                estimated_cost_usd: node.cost_per_token * Self::estimated_tokens(prompt),
            },
            None => RouteDecision {
                target: "Local-Llama-3".to_string(),
                node_id: None,
                estimated_latency_ms: 100.0,
                estimated_cost_usd: 0.0,
            },
        }
    }
}

#[pymodule]
fn inference_router(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<InferenceRouter>()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_local_routing_low_complexity() {
        let router = InferenceRouter::new();
        let decision = router.route_internal(
            "t1".to_string(),
            "summarize this line".to_string(),
            0.2, // < 0.4
            false,
            1.0,
        );
        assert_eq!(decision.target, "Local-Llama-3");
        assert_eq!(decision.node_id, None);
        assert_eq!(decision.estimated_cost_usd, 0.0);
    }

    #[test]
    fn test_frontier_routing_high_complexity() {
        let router = InferenceRouter::new();
        let decision = router.route_internal(
            "t2".to_string(),
            "prove riemann hypothesis".to_string(),
            0.95, // > 0.8
            false,
            10.0,
        );
        assert_eq!(decision.target, "GPT-4-Turbo");
        assert_eq!(decision.node_id, Some("openai".to_string()));
    }

    #[test]
    fn test_fhe_routing_privacy_required() {
        let mut router = InferenceRouter::new();
        router.register_node("fhe_worker_42", 0.3, 120.0, 0.001, true);

        let decision = router.route_internal(
            "t3".to_string(),
            "confidential medical records".to_string(),
            0.5,
            true, // privacy required
            5.0,
        );
        assert_eq!(decision.target, "Decentralized-FHE");
        assert_eq!(decision.node_id, Some("fhe_worker_42".to_string()));
    }
}
