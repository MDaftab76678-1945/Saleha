//! AIEP v0.1 HTTP server binary.
//!
//! Environment:
//! - `AIEP_BIND` (default `127.0.0.1:8787`)
//! - `AIEP_DATABASE_URL` (required PostgreSQL URL)
//! - `AIEP_API_TOKEN` (required bearer token, minimum 32 characters)
//! - `AIEP_ARTIFACT_DIR` (required persistent artifact directory)
//! - `AIEP_TLS_TERMINATED=1` for non-loopback binds behind a TLS reverse proxy

use std::net::SocketAddr;
use std::sync::Arc;

use aiep_harness::HarnessCore;
use aiep_ledger::{AiepLedger, InMemoryLedger, PostgresLedger};
use aiep_runtime::Runtime;
use aiep_server::build_app;
use aiep_verifier::IndependentVerifier;
use uuid::Uuid;

#[tokio::main]
async fn main() {
    if let Err(error) = run().await {
        eprintln!("aiep-server failed: {error}");
        std::process::exit(1);
    }
}

async fn run() -> Result<(), Box<dyn std::error::Error>> {
    let token = std::env::var("AIEP_API_TOKEN").map_err(|_| "AIEP_API_TOKEN must be configured")?;
    if token.trim().len() < 32 {
        return Err("AIEP_API_TOKEN must contain at least 32 non-whitespace characters".into());
    }
    let bind = std::env::var("AIEP_BIND").unwrap_or_else(|_| "127.0.0.1:8787".into());
    let socket: SocketAddr = bind.parse()?;
    if !socket.ip().is_loopback() {
        if token.trim().len() < 48 {
            return Err(
                "non-loopback AIEP_BIND requires an AIEP_API_TOKEN of at least 48 characters"
                    .into(),
            );
        }
        if std::env::var("AIEP_TLS_TERMINATED").ok().as_deref() != Some("1") {
            return Err(
                "non-loopback AIEP_BIND requires TLS termination and AIEP_TLS_TERMINATED=1".into(),
            );
        }
    }
    let dev_ephemeral = std::env::var("AIEP_DEV_EPHEMERAL").ok().as_deref() == Some("1");
    let (ledger, artifact_dir) = if dev_ephemeral {
        let path = std::env::temp_dir().join(format!("aiep-dev-{}", Uuid::new_v4()));
        std::fs::create_dir_all(&path)?;
        (Arc::new(InMemoryLedger::new()) as Arc<dyn AiepLedger>, path)
    } else {
        let database_url = std::env::var("AIEP_DATABASE_URL").map_err(|_| {
            "AIEP_DATABASE_URL must be configured; use AIEP_DEV_EPHEMERAL=1 only for development"
        })?;
        let postgres = PostgresLedger::connect(database_url.trim()).await?;
        postgres.run_migrations().await?;
        let artifact_dir = std::env::var("AIEP_ARTIFACT_DIR")
            .map_err(|_| "AIEP_ARTIFACT_DIR must be configured for persistent artifact storage")?;
        if artifact_dir.trim().is_empty() {
            return Err("AIEP_ARTIFACT_DIR must not be empty".into());
        }
        (
            Arc::new(postgres) as Arc<dyn AiepLedger>,
            std::path::PathBuf::from(artifact_dir),
        )
    };
    std::env::set_var("AIEP_ARTIFACT_DIR", &artifact_dir);
    let harness = Arc::new(HarnessCore::new());
    let verifier = Arc::new(IndependentVerifier::new(ledger.clone()));
    let runtime = Arc::new(Runtime::new_recovered(ledger, harness, verifier).await?);
    let app = build_app(runtime);
    let listener = tokio::net::TcpListener::bind(socket).await?;
    let address = listener.local_addr()?;
    println!("aiep-server listening on {address}");
    let serve_result = axum::serve(listener, app).await;
    if dev_ephemeral {
        let _ = std::fs::remove_dir_all(&artifact_dir);
    }
    serve_result?;
    Ok(())
}
