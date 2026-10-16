pub mod builder;
pub mod macros;

pub use builder::{AgentBuilder, AgentConfig};

#[cfg(test)]
mod tests {
    use super::*;

    define_cognitive_agent!(SanitizerAgent, payload, {
        let clean = payload.iter().map(|b| b.to_ascii_uppercase()).collect();
        Ok(clean)
    });

    define_cognitive_agent!(EchoAgent, payload, {
        let mut res = payload.to_vec();
        res.extend_from_slice(b"_VERIFIED");
        Ok(res)
    });

    #[tokio::test]
    async fn test_agent_macro_execution() {
        let input = b"hello";
        let output = SanitizerAgent::execute(input).await.unwrap();
        assert_eq!(output, b"HELLO");
    }

    #[tokio::test]
    async fn test_agent_pipeline_execution() {
        let input = b"test";
        let pipeline_result = agent_pipeline!(input, SanitizerAgent, EchoAgent).await.unwrap();
        assert_eq!(pipeline_result, b"TEST_VERIFIED");
    }

    #[tokio::test]
    async fn test_empty_input_rejected_by_macro() {
        let res = SanitizerAgent::execute(&[]).await;
        assert!(res.is_err());
    }
}
