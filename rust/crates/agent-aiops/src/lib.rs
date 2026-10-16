pub mod self_healer;

pub use self_healer::{HealthStatus, HealResult, SelfHealingAgent, SystemHealth};

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn test_self_healer_remediation() {
        let mut agent = SelfHealingAgent::new();
        agent.register_remediation("shm_bus_0", "restart_worker_pool.sh");

        // Component healthy -> no action
        agent.update_health(SystemHealth {
            component_id: "shm_bus_0".to_string(),
            status: HealthStatus::Healthy,
            error_logs: vec![],
            last_checked: 100,
        }).await;

        let res = agent.evaluate_and_heal("shm_bus_0").await;
        assert!(!res.healed);

        // Component critical -> triggers remediation
        agent.update_health(SystemHealth {
            component_id: "shm_bus_0".to_string(),
            status: HealthStatus::Critical,
            error_logs: vec!["Memory corruption in ring buffer".to_string()],
            last_checked: 101,
        }).await;

        let res2 = agent.evaluate_and_heal("shm_bus_0").await;
        assert!(res2.healed);
        assert!(res2.action_taken.contains("restart_worker_pool.sh"));
    }
}
