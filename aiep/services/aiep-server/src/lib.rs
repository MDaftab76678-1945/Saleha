//! HTTP API for AIEP v0.1 over the AOR minimal runtime.
//!
//! Every endpoint delegates to `aiep_runtime::Runtime`; nothing here fakes
//! success. Errors are returned as `{"error": {"code": ..., "message": ...}}`
//! with the HTTP status mapped from the runtime error class.

use axum::body::Body;
use axum::extract::{DefaultBodyLimit, Extension};
use axum::http::Request;
use axum::middleware::{self, Next};
use std::sync::Arc;

use aiep_core::{
    utc_now, AgentId, AiepError, AiepResult, Authorization, CapabilityId, LeaseId, Metric,
    ResourceBudget, TaskId, TaskSpec,
};
use aiep_harness::{HarnessOperation, PermissionSet};
use aiep_ledger::AuditRecord;
use aiep_protocol::SystemEvent;
use aiep_runtime::{
    Agent, AgentContext, AgentDescriptor, AgentHealth, AgentInfo, AgentOutput, ExecutionOutcome,
    Lease, Runtime, ScheduledTask, TaskRecord,
};
use aiep_verifier::VerificationReport;
use async_trait::async_trait;
use axum::extract::rejection::JsonRejection;
use axum::extract::{Path, State};
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use axum::{Json, Router};
use serde::Deserialize;
use serde_json::{json, Value};

#[derive(Clone)]
pub struct AppState {
    pub runtime: Arc<Runtime>,
}

#[derive(Debug)]
pub struct ApiError {
    status: StatusCode,
    code: &'static str,
    message: String,
}

impl ApiError {
    fn new(status: StatusCode, code: &'static str, message: impl Into<String>) -> Self {
        Self {
            status,
            code,
            message: message.into(),
        }
    }

    fn invalid_json(rejection: JsonRejection) -> Self {
        Self::new(
            StatusCode::BAD_REQUEST,
            "invalid_json",
            rejection.body_text(),
        )
    }

    fn not_eligible(task_id: TaskId) -> Self {
        Self::new(
            StatusCode::CONFLICT,
            "not_eligible",
            format!("task {task_id} is not eligible to be scheduled right now"),
        )
    }
}

impl From<AiepError> for ApiError {
    fn from(error: AiepError) -> Self {
        let status = match &error {
            AiepError::Validation(_) | AiepError::Schema(_) => StatusCode::BAD_REQUEST,
            AiepError::NotFound(_) => StatusCode::NOT_FOUND,
            AiepError::Unauthorized(_) => StatusCode::FORBIDDEN,
            AiepError::InvalidTransition { .. } | AiepError::BudgetExceeded(_) => {
                StatusCode::CONFLICT
            }
            AiepError::Verification(_) => StatusCode::UNPROCESSABLE_ENTITY,
            AiepError::Agent(_)
            | AiepError::Experiment(_)
            | AiepError::Ledger(_)
            | AiepError::Configuration(_)
            | AiepError::Io(_) => StatusCode::INTERNAL_SERVER_ERROR,
        };
        Self {
            status,
            code: error.code(),
            message: error.to_string(),
        }
    }
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        (
            self.status,
            Json(json!({
                "error": {
                    "code": self.code,
                    "message": self.message,
                }
            })),
        )
            .into_response()
    }
}

type ApiResult<T> = Result<T, ApiError>;

// ---------------------------------------------------------------------------
// Built-in workspace agent registered over HTTP
// ---------------------------------------------------------------------------

/// Deterministic agent that writes a JSON result artifact into the isolated
/// harness workspace and reads it back as evidence.
pub struct WorkspaceEchoAgent {
    descriptor: AgentDescriptor,
}

impl WorkspaceEchoAgent {
    pub fn new(descriptor: AgentDescriptor) -> Self {
        Self { descriptor }
    }
}

#[async_trait]
impl Agent for WorkspaceEchoAgent {
    fn descriptor(&self) -> AgentDescriptor {
        self.descriptor.clone()
    }

    async fn initialize(&self) -> AiepResult<()> {
        Ok(())
    }

    async fn execute(&self, context: AgentContext) -> AiepResult<AgentOutput> {
        let content = serde_json::to_vec(&json!({
            "task_id": context.task_id,
            "agent_id": context.agent_id,
            "title": context.task.title,
            "objective": context.task.objective,
        }))
        .map_err(|error| AiepError::Agent(error.to_string()))?;

        let outcome = context
            .harness
            .execute_operation(
                &context.harness_context,
                &context.workspace,
                HarnessOperation::WriteWorkspace {
                    relative_path: "result.json".into(),
                    content: content.clone(),
                },
            )
            .await?;
        let artifact = outcome
            .artifacts
            .first()
            .cloned()
            .ok_or_else(|| AiepError::Agent("harness produced no artifact".into()))?;
        let read_check = context
            .harness
            .execute_operation(
                &context.harness_context,
                &context.workspace,
                HarnessOperation::ReadArtifact {
                    relative_path: "result.json".into(),
                },
            )
            .await?;
        let mut evidence = outcome.evidence;
        evidence.extend(read_check.evidence);
        Ok(AgentOutput {
            success: true,
            artifacts: vec![artifact],
            metrics: vec![Metric::new(
                "bytes_written",
                content.len() as f64,
                Some("bytes"),
            )],
            logs: outcome.logs,
            evidence,
            detail: None,
        })
    }

    async fn health_check(&self) -> AiepResult<AgentHealth> {
        Ok(AgentHealth::healthy("workspace-echo agent ok"))
    }

    async fn shutdown(&self) -> AiepResult<()> {
        Ok(())
    }
}

// ---------------------------------------------------------------------------
// Request payloads
// ---------------------------------------------------------------------------

#[derive(Debug, Deserialize)]
pub struct AuthorizeRequest {
    // Identity is intentionally not accepted from request payloads; the authenticated token is authoritative.
    #[serde(default)]
    pub reason: Option<String>,
}

#[derive(Debug, Deserialize)]
pub struct SuspendRequest {
    pub reason: String,
}

#[derive(Debug, Deserialize)]
pub struct RegisterAgentRequest {
    pub name: String,
    #[serde(default = "default_agent_version")]
    pub version: String,
    #[serde(default)]
    pub description: String,
    #[serde(default)]
    pub capabilities: Vec<CapabilityId>,
    #[serde(default)]
    pub resource_limits: Option<ResourceBudget>,
    #[serde(default)]
    pub permissions: Vec<String>,
}

fn default_agent_version() -> String {
    "1.0.0".into()
}

// ---------------------------------------------------------------------------
// Handlers
// ---------------------------------------------------------------------------

async fn health() -> Json<Value> {
    Json(json!({"status": "ok"}))
}

async fn create_task(
    State(state): State<AppState>,
    payload: Result<Json<TaskSpec>, JsonRejection>,
) -> ApiResult<(StatusCode, Json<TaskRecord>)> {
    let Json(spec) = payload.map_err(ApiError::invalid_json)?;
    let record = state.runtime.create_task(spec).await?;
    Ok((StatusCode::CREATED, Json(record)))
}

async fn list_tasks(State(state): State<AppState>) -> Json<Vec<TaskRecord>> {
    Json(state.runtime.list_tasks().await)
}

async fn get_task(
    State(state): State<AppState>,
    Path(task_id): Path<TaskId>,
) -> ApiResult<Json<TaskRecord>> {
    Ok(Json(state.runtime.get_task(task_id).await?))
}

async fn formalize_task(
    State(state): State<AppState>,
    Path(task_id): Path<TaskId>,
) -> ApiResult<Json<TaskRecord>> {
    Ok(Json(state.runtime.formalize(task_id).await?))
}

async fn plan_task(
    State(state): State<AppState>,
    Path(task_id): Path<TaskId>,
) -> ApiResult<Json<TaskRecord>> {
    Ok(Json(state.runtime.plan(task_id).await?))
}

async fn authorize_task(
    State(state): State<AppState>,
    Extension(principal): Extension<AuthenticatedPrincipal>,
    Path(task_id): Path<TaskId>,
    payload: Result<Json<AuthorizeRequest>, JsonRejection>,
) -> ApiResult<Json<TaskRecord>> {
    let Json(request) = payload.map_err(ApiError::invalid_json)?;
    let mut authorization = Authorization::new(principal.0);
    authorization.reason = request.reason;
    Ok(Json(state.runtime.authorize(task_id, authorization).await?))
}

async fn schedule_task(
    State(state): State<AppState>,
    Path(task_id): Path<TaskId>,
) -> ApiResult<Json<ScheduledTask>> {
    match state.runtime.schedule_task(task_id).await? {
        Some(scheduled) => Ok(Json(scheduled)),
        None => Err(ApiError::not_eligible(task_id)),
    }
}

async fn schedule_next(State(state): State<AppState>) -> ApiResult<Json<Option<ScheduledTask>>> {
    Ok(Json(state.runtime.schedule_next().await?))
}

async fn execute_task(
    State(state): State<AppState>,
    Path(task_id): Path<TaskId>,
) -> ApiResult<Json<ExecutionOutcome>> {
    Ok(Json(state.runtime.execute_scheduled(task_id).await?))
}

async fn verify_task(
    State(state): State<AppState>,
    Path(task_id): Path<TaskId>,
) -> ApiResult<Json<VerificationReport>> {
    let spec = state
        .runtime
        .verification_spec_for_output(task_id, Vec::new())
        .await?;
    let report = state.runtime.verify_and_complete(task_id, &spec).await?;
    Ok(Json(report))
}

async fn cancel_task(
    State(state): State<AppState>,
    Path(task_id): Path<TaskId>,
) -> ApiResult<Json<TaskRecord>> {
    Ok(Json(state.runtime.cancel_task(task_id).await?))
}

async fn suspend_task(
    State(state): State<AppState>,
    Path(task_id): Path<TaskId>,
    payload: Result<Json<SuspendRequest>, JsonRejection>,
) -> ApiResult<Json<TaskRecord>> {
    let Json(request) = payload.map_err(ApiError::invalid_json)?;
    Ok(Json(
        state.runtime.suspend_task(task_id, &request.reason).await?,
    ))
}

async fn resume_task(
    State(state): State<AppState>,
    Path(task_id): Path<TaskId>,
) -> ApiResult<Json<TaskRecord>> {
    Ok(Json(state.runtime.resume_task(task_id).await?))
}

async fn retry_task(
    State(state): State<AppState>,
    Path(task_id): Path<TaskId>,
) -> ApiResult<Json<TaskRecord>> {
    Ok(Json(state.runtime.request_retry(task_id).await?))
}

async fn task_events(
    State(state): State<AppState>,
    Path(task_id): Path<TaskId>,
) -> ApiResult<Json<Vec<SystemEvent>>> {
    Ok(Json(state.runtime.task_events(task_id).await?))
}

async fn register_agent(
    State(state): State<AppState>,
    payload: Result<Json<RegisterAgentRequest>, JsonRejection>,
) -> ApiResult<(StatusCode, Json<AgentInfo>)> {
    let Json(request) = payload.map_err(ApiError::invalid_json)?;
    let permissions = PermissionSet::from_strs(&request.permissions).map_err(ApiError::from)?;
    let resource_limits = request.resource_limits.unwrap_or_default();
    let descriptor = AgentDescriptor::new(request.name, request.version, resource_limits)
        .with_description(request.description)
        .with_capabilities(request.capabilities);
    let agent = Arc::new(WorkspaceEchoAgent::new(descriptor.clone()));
    state
        .runtime
        .register_agent(descriptor.clone(), agent, permissions)
        .await?;
    let info = state.runtime.initialize_agent(descriptor.id).await?;
    Ok((StatusCode::CREATED, Json(info)))
}

async fn list_agents(State(state): State<AppState>) -> Json<Vec<AgentInfo>> {
    Json(state.runtime.list_agents().await)
}

async fn get_agent(
    State(state): State<AppState>,
    Path(agent_id): Path<AgentId>,
) -> ApiResult<Json<AgentInfo>> {
    Ok(Json(state.runtime.get_agent(agent_id).await?))
}

async fn health_check_agent(
    State(state): State<AppState>,
    Path(agent_id): Path<AgentId>,
) -> ApiResult<Json<AgentHealth>> {
    Ok(Json(state.runtime.health_check_agent(agent_id).await?))
}

async fn shutdown_agent(
    State(state): State<AppState>,
    Path(agent_id): Path<AgentId>,
) -> ApiResult<StatusCode> {
    state.runtime.shutdown_agent(agent_id).await?;
    Ok(StatusCode::NO_CONTENT)
}

async fn list_leases(State(state): State<AppState>) -> Json<Vec<Lease>> {
    Json(state.runtime.list_leases().await)
}

async fn expire_leases(State(state): State<AppState>) -> ApiResult<Json<Vec<LeaseId>>> {
    Ok(Json(state.runtime.expire_leases(utc_now()).await?))
}

async fn audit_records(State(state): State<AppState>) -> ApiResult<Json<Vec<AuditRecord>>> {
    Ok(Json(state.runtime.audit_records().await?))
}

#[derive(Clone, Debug)]
struct AuthenticatedPrincipal(String);

/// Bearer-token authentication for every control-plane route except liveness.
/// The token is a single-operator credential; deployments needing multiple
/// users should replace this with an OIDC/JWT verifier and role mapping.
fn constant_time_token_eq(left: &[u8], right: &[u8]) -> bool {
    let mut difference = left.len() ^ right.len();
    for index in 0..left.len().max(right.len()) {
        let a = left.get(index).copied().unwrap_or(0);
        let b = right.get(index).copied().unwrap_or(0);
        difference |= (a ^ b) as usize;
    }
    difference == 0
}

async fn require_api_token(mut request: Request<Body>, next: Next) -> Response {
    if request.uri().path() == "/health" {
        return next.run(request).await;
    }
    let Some(expected) = std::env::var("AIEP_API_TOKEN")
        .ok()
        .filter(|value| !value.trim().is_empty())
    else {
        return ApiError::new(
            StatusCode::SERVICE_UNAVAILABLE,
            "auth_not_configured",
            "AIEP_API_TOKEN is not configured",
        )
        .into_response();
    };
    let supplied = request
        .headers()
        .get(axum::http::header::AUTHORIZATION)
        .and_then(|value| value.to_str().ok())
        .and_then(|value| value.strip_prefix("Bearer "));
    if !supplied
        .map(|value| constant_time_token_eq(value.as_bytes(), expected.as_bytes()))
        .unwrap_or(false)
    {
        return ApiError::new(
            StatusCode::UNAUTHORIZED,
            "unauthorized",
            "valid bearer token required",
        )
        .into_response();
    }
    request
        .extensions_mut()
        .insert(AuthenticatedPrincipal("aiep-api-token".into()));
    next.run(request).await
}
// ---------------------------------------------------------------------------
// Router
// ---------------------------------------------------------------------------

pub fn build_app(runtime: Arc<Runtime>) -> Router {
    Router::new()
        .route("/health", get(health))
        .route("/tasks", get(list_tasks).post(create_task))
        .route("/tasks/:id", get(get_task))
        .route("/tasks/:id/formalize", post(formalize_task))
        .route("/tasks/:id/plan", post(plan_task))
        .route("/tasks/:id/authorize", post(authorize_task))
        .route("/tasks/:id/schedule", post(schedule_task))
        .route("/tasks/:id/execute", post(execute_task))
        .route("/tasks/:id/verify", post(verify_task))
        .route("/tasks/:id/cancel", post(cancel_task))
        .route("/tasks/:id/suspend", post(suspend_task))
        .route("/tasks/:id/resume", post(resume_task))
        .route("/tasks/:id/retry", post(retry_task))
        .route("/tasks/:id/events", get(task_events))
        .route("/schedule/next", post(schedule_next))
        .route("/agents", get(list_agents).post(register_agent))
        .route("/agents/:id", get(get_agent))
        .route("/agents/:id/health", post(health_check_agent))
        .route("/agents/:id/shutdown", post(shutdown_agent))
        .route("/leases", get(list_leases))
        .route("/leases/expire", post(expire_leases))
        .route("/audit", get(audit_records))
        .layer(DefaultBodyLimit::max(1_048_576))
        .layer(middleware::from_fn(require_api_token))
        .with_state(AppState { runtime })
}

#[cfg(test)]
mod tests {
    use super::*;
    use aiep_harness::HarnessCore;
    use aiep_ledger::InMemoryLedger;
    use aiep_verifier::IndependentVerifier;
    use axum::body::Body;
    use axum::http::{Method, Request};
    use tower::ServiceExt;

    async fn send_raw(
        app: &Router,
        method: Method,
        uri: &str,
        body: Option<&str>,
    ) -> (StatusCode, Value) {
        let mut builder = Request::builder()
            .method(method)
            .uri(uri)
            .header("authorization", "Bearer test-token");
        if body.is_some() {
            builder = builder.header("content-type", "application/json");
        }
        let body = match body {
            Some(text) => Body::from(text.to_string()),
            None => Body::empty(),
        };
        let request = builder.body(body).unwrap();
        let response = app.clone().oneshot(request).await.unwrap();
        let status = response.status();
        let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let value = if bytes.is_empty() {
            Value::Null
        } else {
            serde_json::from_slice(&bytes).unwrap()
        };
        (status, value)
    }

    async fn send(
        app: &Router,
        method: Method,
        uri: &str,
        body: Option<Value>,
    ) -> (StatusCode, Value) {
        let serialized = body.map(|value| value.to_string());
        send_raw(app, method, uri, serialized.as_deref()).await
    }

    fn app() -> Router {
        std::env::set_var("AIEP_API_TOKEN", "test-token");
        let ledger = Arc::new(InMemoryLedger::new());
        let harness = Arc::new(HarnessCore::new());
        let verifier = Arc::new(IndependentVerifier::new(ledger.clone()));
        let runtime =
            Arc::new(Runtime::new(ledger, harness, verifier).expect("runtime should initialize"));
        build_app(runtime)
    }

    #[tokio::test]
    async fn control_plane_requires_bearer_authentication() {
        let app = app();
        let request = Request::builder()
            .method(Method::GET)
            .uri("/tasks")
            .body(Body::empty())
            .unwrap();
        let response = app.clone().oneshot(request).await.unwrap();
        assert_eq!(response.status(), StatusCode::UNAUTHORIZED);

        let request = Request::builder()
            .method(Method::GET)
            .uri("/health")
            .body(Body::empty())
            .unwrap();
        let response = app.oneshot(request).await.unwrap();
        assert_eq!(response.status(), StatusCode::OK);
    }

    #[tokio::test]
    async fn health_and_unknown_task_return_structured_json() {
        let app = app();
        let (status, body) = send(&app, Method::GET, "/health", None).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(body["status"], "ok");

        let missing = TaskId::new_v4();
        let (status, body) = send(&app, Method::GET, &format!("/tasks/{missing}"), None).await;
        assert_eq!(status, StatusCode::NOT_FOUND);
        assert_eq!(body["error"]["code"], "not_found");

        let (status, body) = send(
            &app,
            Method::POST,
            &format!("/tasks/{missing}/schedule"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::NOT_FOUND);
        assert_eq!(body["error"]["code"], "not_found");
    }

    #[tokio::test]
    async fn end_to_end_task_lifecycle_over_http() {
        let app = app();
        let capability = CapabilityId::new_v4();

        let (status, agent) = send(
            &app,
            Method::POST,
            "/agents",
            Some(json!({
                "name": "http-workspace-agent",
                "capabilities": [capability],
                "permissions": ["write_workspace", "read_artifact"],
            })),
        )
        .await;
        assert_eq!(status, StatusCode::CREATED, "{agent}");
        assert_eq!(agent["state"], "READY");
        let agent_id = agent["descriptor"]["id"].as_str().unwrap().to_string();

        let task_id = TaskId::new_v4();
        let (status, created) = send(
            &app,
            Method::POST,
            "/tasks",
            Some(json!({
                "id": task_id,
                "title": "HTTP task",
                "objective": "Produce a verified JSON result",
                "required_capabilities": [capability],
            })),
        )
        .await;
        assert_eq!(status, StatusCode::CREATED, "{created}");
        assert_eq!(created["status"], "CREATED");

        for action in ["formalize", "plan"] {
            let (status, record) = send(
                &app,
                Method::POST,
                &format!("/tasks/{task_id}/{action}"),
                None,
            )
            .await;
            assert_eq!(status, StatusCode::OK, "{record}");
        }
        let (status, authorized) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/authorize"),
            Some(json!({"authorized_by": "host-operator"})),
        )
        .await;
        assert_eq!(status, StatusCode::OK, "{authorized}");
        assert_eq!(authorized["status"], "AUTHORIZED");

        let (status, scheduled) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/schedule"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK, "{scheduled}");
        assert_eq!(scheduled["task_id"], task_id.to_string());
        assert_eq!(scheduled["agent_id"], agent_id);

        let (status, body) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/schedule"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::CONFLICT);
        assert_eq!(body["error"]["code"], "not_eligible");

        let (status, executed) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/execute"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK, "{executed}");
        assert_eq!(executed["status"], "VERIFYING");
        assert!(executed["artifact"]["sha256"].is_string());

        let (status, report) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/verify"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK, "{report}");
        assert_eq!(report["passed"], true);

        let (status, completed) = send(&app, Method::GET, &format!("/tasks/{task_id}"), None).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(completed["status"], "COMPLETED");

        let (status, events) =
            send(&app, Method::GET, &format!("/tasks/{task_id}/events"), None).await;
        assert_eq!(status, StatusCode::OK);
        let kinds: Vec<&str> = events
            .as_array()
            .unwrap()
            .iter()
            .map(|event| event["event_type"].as_str().unwrap())
            .collect();
        assert!(kinds.contains(&"task.completed"));
        assert!(kinds.contains(&"verification.passed"));

        let (status, audit) = send(&app, Method::GET, "/audit", None).await;
        assert_eq!(status, StatusCode::OK);
        assert!(audit
            .as_array()
            .unwrap()
            .iter()
            .any(|record| record["action"] == "task.completed"));

        let (status, agent_info) =
            send(&app, Method::GET, &format!("/agents/{agent_id}"), None).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(agent_info["state"], "READY");

        let (status, body) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/verify"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::CONFLICT);
        assert_eq!(body["error"]["code"], "invalid_transition");
    }

    #[tokio::test]
    async fn invalid_inputs_return_4xx_json() {
        let app = app();

        let (status, body) = send_raw(&app, Method::POST, "/tasks", Some("{not json")).await;
        assert_eq!(status, StatusCode::BAD_REQUEST);
        assert_eq!(body["error"]["code"], "invalid_json");

        let (status, body) = send(
            &app,
            Method::POST,
            "/tasks",
            Some(json!({"id": TaskId::new_v4(), "title": "  ", "objective": "x"})),
        )
        .await;
        assert_eq!(status, StatusCode::BAD_REQUEST);
        assert_eq!(body["error"]["code"], "validation_error");

        let (status, body) = send(
            &app,
            Method::POST,
            "/agents",
            Some(json!({"name": "bad-agent", "permissions": ["launch_missiles"]})),
        )
        .await;
        assert_eq!(status, StatusCode::BAD_REQUEST);
        assert_eq!(body["error"]["code"], "validation_error");

        let missing_agent = AgentId::new_v4();
        let (status, body) =
            send(&app, Method::GET, &format!("/agents/{missing_agent}"), None).await;
        assert_eq!(status, StatusCode::NOT_FOUND);
        assert_eq!(body["error"]["code"], "not_found");
    }

    #[tokio::test]
    async fn schedule_next_priority_cancel_and_lease_endpoints() {
        let app = app();
        let (status, body) = send(&app, Method::POST, "/schedule/next", None).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(body, Value::Null);

        let capability = CapabilityId::new_v4();
        let (status, agent) = send(
            &app,
            Method::POST,
            "/agents",
            Some(json!({
                "name": "priority-agent",
                "capabilities": [capability],
                "permissions": ["write_workspace", "read_artifact"],
            })),
        )
        .await;
        assert_eq!(status, StatusCode::CREATED, "{agent}");
        let agent_id = AgentId::parse_str(agent["descriptor"]["id"].as_str().unwrap()).unwrap();

        let low_id = TaskId::new_v4();
        let high_id = TaskId::new_v4();
        for (task_id, priority, title) in
            [(low_id, 5, "Low priority"), (high_id, 240, "High priority")]
        {
            let (status, body) = send(
                &app,
                Method::POST,
                "/tasks",
                Some(json!({
                    "id": task_id,
                    "title": title,
                    "objective": "Do the task",
                    "priority": priority,
                    "required_capabilities": [capability],
                })),
            )
            .await;
            assert_eq!(status, StatusCode::CREATED, "{body}");
            for action in ["formalize", "plan"] {
                let (status, _) = send(
                    &app,
                    Method::POST,
                    &format!("/tasks/{task_id}/{action}"),
                    None,
                )
                .await;
                assert_eq!(status, StatusCode::OK);
            }
            let (status, body) = send(
                &app,
                Method::POST,
                &format!("/tasks/{task_id}/authorize"),
                Some(json!({"authorized_by": "host-operator"})),
            )
            .await;
            assert_eq!(status, StatusCode::OK, "{body}");
        }

        let (status, scheduled) = send(&app, Method::POST, "/schedule/next", None).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(scheduled["task_id"], high_id.to_string());

        let (status, body) = send(
            &app,
            Method::POST,
            &format!("/tasks/{low_id}/schedule"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::CONFLICT);
        assert_eq!(body["error"]["code"], "not_eligible");

        let (status, cancelled) = send(
            &app,
            Method::POST,
            &format!("/tasks/{high_id}/cancel"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK, "{cancelled}");
        assert_eq!(cancelled["status"], "CANCELLED");

        let (status, agent_info) =
            send(&app, Method::GET, &format!("/agents/{agent_id}"), None).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(agent_info["state"], "READY");

        // Cancelling a terminal task is rejected, not a silent no-op.
        let (status, body) = send(
            &app,
            Method::POST,
            &format!("/tasks/{high_id}/cancel"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::BAD_REQUEST);
        assert_eq!(body["error"]["code"], "validation_error");

        let (status, scheduled) = send(
            &app,
            Method::POST,
            &format!("/tasks/{low_id}/schedule"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK, "{scheduled}");
        assert_eq!(scheduled["task_id"], low_id.to_string());

        let (status, leases) = send(&app, Method::GET, "/leases", None).await;
        assert_eq!(status, StatusCode::OK);
        let all_leases = leases.as_array().unwrap();
        // The cancelled task's lease is retained with a release timestamp.
        assert_eq!(all_leases.len(), 2);
        let active: Vec<&Value> = all_leases
            .iter()
            .filter(|lease| lease["released_at"].is_null())
            .collect();
        assert_eq!(active.len(), 1);
        assert_eq!(active[0]["task_id"], low_id.to_string());

        let (status, expired) = send(&app, Method::POST, "/leases/expire", None).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(expired, json!([]));

        let (status, health) = send(
            &app,
            Method::POST,
            &format!("/agents/{agent_id}/health"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(health["healthy"], true);

        let (status, body) = send(
            &app,
            Method::POST,
            &format!("/agents/{agent_id}/shutdown"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::NO_CONTENT);
        assert_eq!(body, Value::Null);
    }

    #[tokio::test]
    async fn suspend_and_resume_roundtrip_over_http() {
        let app = app();
        let capability = CapabilityId::new_v4();
        let (status, agent) = send(
            &app,
            Method::POST,
            "/agents",
            Some(json!({
                "name": "suspendable-agent",
                "capabilities": [capability],
                "permissions": ["write_workspace", "read_artifact"],
            })),
        )
        .await;
        assert_eq!(status, StatusCode::CREATED, "{agent}");
        let agent_id = AgentId::parse_str(agent["descriptor"]["id"].as_str().unwrap()).unwrap();

        let task_id = TaskId::new_v4();
        let (status, body) = send(
            &app,
            Method::POST,
            "/tasks",
            Some(json!({
                "id": task_id,
                "title": "Suspendable task",
                "objective": "Verify suspend and resume",
                "required_capabilities": [capability],
            })),
        )
        .await;
        assert_eq!(status, StatusCode::CREATED, "{body}");
        for action in ["formalize", "plan"] {
            let (status, _) = send(
                &app,
                Method::POST,
                &format!("/tasks/{task_id}/{action}"),
                None,
            )
            .await;
            assert_eq!(status, StatusCode::OK);
        }
        let (status, _) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/authorize"),
            Some(json!({"authorized_by": "host-operator"})),
        )
        .await;
        assert_eq!(status, StatusCode::OK);
        let (status, _) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/schedule"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK);
        let (status, executed) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/execute"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK, "{executed}");
        assert_eq!(executed["status"], "VERIFYING");
        assert_eq!(
            {
                let (_, info) = send(&app, Method::GET, &format!("/agents/{agent_id}"), None).await;
                info["state"].clone()
            },
            json!("BUSY")
        );

        // Suspending in Verifying releases the agent; no verification is allowed
        // until the task is resumed and re-executed.
        let (status, suspended) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/suspend"),
            Some(json!({"reason": "operator pause"})),
        )
        .await;
        assert_eq!(status, StatusCode::OK, "{suspended}");
        assert_eq!(suspended["status"], "SUSPENDED");
        let (status, agent_info) =
            send(&app, Method::GET, &format!("/agents/{agent_id}"), None).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(agent_info["state"], "READY");
        let (status, body) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/verify"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::CONFLICT, "{body}");
        assert_eq!(body["error"]["code"], "invalid_transition");

        let (status, resumed) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/resume"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK, "{resumed}");
        assert_eq!(resumed["status"], "SCHEDULED");
        assert!(resumed["assigned_agent"].is_null());

        let (status, scheduled) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/schedule"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK, "{scheduled}");
        assert_eq!(scheduled["attempt_number"], 2);
        let (status, _) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/execute"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK);
        let (status, report) = send(
            &app,
            Method::POST,
            &format!("/tasks/{task_id}/verify"),
            None,
        )
        .await;
        assert_eq!(status, StatusCode::OK, "{report}");
        assert_eq!(report["passed"], true);
        let (status, completed) = send(&app, Method::GET, &format!("/tasks/{task_id}"), None).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(completed["status"], "COMPLETED");
        assert_eq!(completed["attempts"].as_array().unwrap().len(), 2);
    }
}
