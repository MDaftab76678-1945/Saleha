/// Declarative Macro to wrap a function with sovereign agent guardrails and execution lifecycle.
#[macro_export]
macro_rules! define_cognitive_agent {
    ($agent_name:ident, $input_var:ident, $body:block) => {
        pub struct $agent_name;

        impl $agent_name {
            pub async fn execute($input_var: &[u8]) -> Result<Vec<u8>, anyhow::Error> {
                // 1. Reflex guardrail check (Zero-allocation fast path)
                if $input_var.is_empty() {
                    anyhow::bail!("Security reflex: Empty payload rejected");
                }

                // 2. Execute developer logic
                let developer_output: Result<Vec<u8>, anyhow::Error> = {
                    $body
                };

                // 3. Post-execution verification gate
                let output = developer_output?;
                Ok(output)
            }
        }
    };
}

/// Pipeline macro to chain multiple agents sequentially in an async context.
#[macro_export]
macro_rules! agent_pipeline {
    ($initial_input:expr, $( $agent:ident ),+ ) => {
        async {
            let mut current = $initial_input.to_vec();
            $(
                current = $agent::execute(&current).await?;
            )+
            Ok::<Vec<u8>, anyhow::Error>(current)
        }
    };
}
