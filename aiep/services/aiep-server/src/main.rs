//! AIEP v0.1 HTTP server binary.
//!
//! Environment:
//! - `AIEP_BIND` (default `127.0.0.1:8787`)
//! - `AIEP_DATABASE_URL` (optional PostgreSQL URL; in-memory ledger if unset)

use std::net::SocketAddr;
use std::sync::Arc;

use aiep_harness::HarnessCore;
use aiep_ledger::{AiepLedger, InMemoryLedger, PostgresLedger};
use aiep_runtime::Runtime;
use aiep_server::build_app;
use aiep_verifier::IndependentVerifier;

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
    if !socket.ip().is_loopback() && token.trim().len() < 48 {
        return Err("non-loopback AIEP_BIND requires an AIEP_API_TOKEN of at least 48 characters".into());
    }
    let ledger: Arc<dyn AiepLedger> = match std::env::var("AIEP_DATABASE_URL") {
        Ok(url) if !url.trim().is_empty() => {
            let postgres = PostgresLedger::connect(url.trim()).await?;
            postgres.run_migrations().await?;
            Arc::new(postgres)
        }
        _ => Arc::new(InMemoryLedger::new()),
    };
    let harness = Arc::new(HarnessCore::new());
    let verifier = Arc::new(IndependentVerifier::new(ledger.clone()));
    let runtime = Arc::new(Runtime::new(ledger, harness, verifier)?);
    let app = build_app(runtime);
    let listener = tokio::net::TcpListener::bind(socket).await?;
    let address = listener.local_addr()?;
    println!("aiep-server listening on {address}");
    axum::serve(listener, app).await?;
    Ok(())
}
