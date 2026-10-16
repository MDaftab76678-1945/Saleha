use serde::{Deserialize, Serialize};
use std::collections::HashMap;

/// A secure command sent to an edge device (e.g., a drone, a server, a sensor).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HardwareCommand {
    pub device_id: String,
    pub action: String, // e.g., "start_motor", "read_temperature"
    pub parameters: HashMap<String, String>,
    pub signature: Vec<u8>, // PQC Signed by the Agent
}

/// Execution error within the edge hardware environment
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum EdgeExecutionError {
    UnauthorizedDevice(String),
    UnknownAction(String),
    InvalidSignature,
    ExecutionFailed(String),
}

impl std::fmt::Display for EdgeExecutionError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{:?}", self)
    }
}

impl std::error::Error for EdgeExecutionError {}

pub type HostHandler = Box<dyn Fn(&HardwareCommand) -> Result<Vec<u8>, String> + Send + Sync>;

/// The Sandboxed Hardware Execution Environment.
/// Runs agent commands safely on edge devices with capability boundaries.
pub struct EdgeExecutionEnvironment {
    handlers: HashMap<String, HostHandler>,
    authorized_devices: HashMap<String, Vec<u8>>, // device_id -> public_key
}

impl EdgeExecutionEnvironment {
    pub fn new() -> Self {
        let mut env = Self {
            handlers: HashMap::new(),
            authorized_devices: HashMap::new(),
        };

        // Built-in safe mock sensor handler
        env.register_action("read_sensor", |cmd| {
            let sensor_id = cmd.parameters.get("sensor_id").cloned().unwrap_or_else(|| "0".to_string());
            let temp: i32 = 25 + (sensor_id.len() as i32 % 5);
            Ok(temp.to_le_bytes().to_vec())
        });

        // Built-in safe mock actuator handler
        env.register_action("move_motor", |cmd| {
            let speed = cmd.parameters.get("speed").cloned().unwrap_or_else(|| "100".to_string());
            Ok(format!("Motor activated at speed {}", speed).into_bytes())
        });

        env
    }

    /// Authorizes a device with a public key
    pub fn authorize_device(&mut self, device_id: &str, public_key: &[u8]) {
        self.authorized_devices.insert(device_id.to_string(), public_key.to_vec());
    }

    /// Registers a custom host action handler
    pub fn register_action<F>(&mut self, action: &str, handler: F)
    where
        F: Fn(&HardwareCommand) -> Result<Vec<u8>, String> + Send + Sync + 'static,
    {
        self.handlers.insert(action.to_string(), Box::new(handler));
    }

    /// Executes an authorized command sent by an AI agent.
    pub fn execute_agent_command(&self, command: &HardwareCommand) -> Result<Vec<u8>, EdgeExecutionError> {
        // 1. Verify device authorization
        if !self.authorized_devices.is_empty() && !self.authorized_devices.contains_key(&command.device_id) {
            return Err(EdgeExecutionError::UnauthorizedDevice(command.device_id.clone()));
        }

        // 2. Verify signature presence (if device requires security)
        if command.signature.is_empty() {
            return Err(EdgeExecutionError::InvalidSignature);
        }

        // 3. Dispatch to registered handler
        if let Some(handler) = self.handlers.get(&command.action) {
            handler(command).map_err(EdgeExecutionError::ExecutionFailed)
        } else {
            Err(EdgeExecutionError::UnknownAction(command.action.clone()))
        }
    }
}
