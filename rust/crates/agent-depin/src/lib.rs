pub mod hardware_abstraction;

pub use hardware_abstraction::{
    EdgeExecutionEnvironment, EdgeExecutionError, HardwareCommand,
};

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;

    #[test]
    fn test_edge_execution_success() {
        let mut env = EdgeExecutionEnvironment::new();
        env.authorize_device("drone_unit_7", b"dummy_pubkey");

        let mut params = HashMap::new();
        params.insert("sensor_id".to_string(), "lidar_0".to_string());

        let cmd = HardwareCommand {
            device_id: "drone_unit_7".to_string(),
            action: "read_sensor".to_string(),
            parameters: params,
            signature: vec![0xDE, 0xAD, 0xBE, 0xEF],
        };

        let result = env.execute_agent_command(&cmd);
        assert!(result.is_ok());
        let bytes = result.unwrap();
        assert_eq!(bytes.len(), 4);
    }

    #[test]
    fn test_edge_execution_unauthorized_device() {
        let mut env = EdgeExecutionEnvironment::new();
        env.authorize_device("authorized_node", b"key");

        let cmd = HardwareCommand {
            device_id: "rogue_device".to_string(),
            action: "read_sensor".to_string(),
            parameters: HashMap::new(),
            signature: vec![1, 2, 3],
        };

        let res = env.execute_agent_command(&cmd);
        assert!(matches!(res, Err(EdgeExecutionError::UnauthorizedDevice(_))));
    }

    #[test]
    fn test_edge_execution_missing_signature() {
        let env = EdgeExecutionEnvironment::new();
        let cmd = HardwareCommand {
            device_id: "node_0".to_string(),
            action: "read_sensor".to_string(),
            parameters: HashMap::new(),
            signature: vec![],
        };

        let res = env.execute_agent_command(&cmd);
        assert!(matches!(res, Err(EdgeExecutionError::InvalidSignature)));
    }
}
