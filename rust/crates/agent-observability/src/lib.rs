pub mod benchmarks;
pub mod telemetry;

pub use benchmarks::BenchmarkHarness;
pub use telemetry::{LatencyMetrics, TelemetryRecorder};

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_telemetry_recording_and_percentiles() {
        let recorder = TelemetryRecorder::new();
        // Record known latencies: 10, 20, ..., 100
        for i in 1..=10 {
            recorder.record_latency(i * 10);
        }

        assert_eq!(recorder.total_operations(), 10);
        assert_eq!(recorder.total_errors(), 0);

        let metrics = recorder.get_metrics();
        assert_eq!(metrics.count, 10);
        assert_eq!(metrics.min_micros, 10);
        assert_eq!(metrics.max_micros, 100);
        assert!(metrics.p50_micros >= 50 && metrics.p50_micros <= 60);
    }

    #[test]
    fn test_benchmark_harness_runs() {
        let harness = BenchmarkHarness::new();
        let zk_metrics = harness.bench_zkml_proving(5);
        assert_eq!(zk_metrics.count, 5);

        let fhe_metrics = harness.bench_fhe_addition(5);
        assert_eq!(fhe_metrics.count, 10); // Cumulative with same recorder
    }
}
