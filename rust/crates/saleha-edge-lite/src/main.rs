use saleha_edge_lite::{compute_payload_hash, local_guardrail_check, EdgeAction};
use std::time::Duration;
use tokio::sync::mpsc;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    println!("🛰️ [SALEHA EDGE] Initializing lightweight daemon on Device: drone-001...");

    let (tx, mut rx) = mpsc::channel::<EdgeAction>(100);

    // Spawn background worker for deferred ZK proof submission
    tokio::spawn(async move {
        while let Some(action) = rx.recv().await {
            if action.requires_network {
                println!(
                    "📡 [SALEHA EDGE] Queueing action {} with hash {} for network relay.",
                    action.action_id, action.payload_hash
                );
            }
        }
    });

    let args: Vec<String> = std::env::args().collect();
    let once = args.iter().any(|a| a == "--once");

    let sensor_data = "Navigate to waypoint 45.2, -122.3. Avoid obstacles.";

    if local_guardrail_check(sensor_data).await {
        println!("🛡️ [SALEHA EDGE] Local guardrail PASSED. Executing physical action.");
        let action = EdgeAction {
            action_id: format!("act-{}", chrono::Utc::now().timestamp()),
            device_id: "drone-001".to_string(),
            payload_hash: compute_payload_hash(sensor_data),
            requires_network: true,
        };
        let _ = tx.send(action).await;
    } else {
        eprintln!("🚫 [SALEHA EDGE] Local guardrail BLOCKED malicious prompt.");
    }

    if once {
        return Ok(());
    }

    tokio::time::sleep(Duration::from_millis(100)).await;
    Ok(())
}
