use crate::telemetry::{LatencyMetrics, TelemetryRecorder};
use std::time::Instant;

pub struct BenchmarkHarness {
    pub recorder: TelemetryRecorder,
}

impl BenchmarkHarness {
    pub fn new() -> Self {
        Self {
            recorder: TelemetryRecorder::new(),
        }
    }

    /// Benchmarks zkML proof generation simulation
    pub fn bench_zkml_proving(&self, iterations: usize) -> LatencyMetrics {
        let mock_weights = vec![0u8; 1024 * 64];
        let mock_input = vec![0u8; 256];

        for _ in 0..iterations {
            let start = Instant::now();
            let _proof = generate_zk_proof_simulated(&mock_weights, &mock_input);
            let elapsed = start.elapsed().as_micros() as u64;
            self.recorder.record_latency(elapsed);
        }

        self.recorder.get_metrics()
    }

    /// Benchmarks FHE homomorphic addition simulation
    pub fn bench_fhe_addition(&self, iterations: usize) -> LatencyMetrics {
        let (ct1, ct2) = (vec![10u8; 64], vec![20u8; 64]);

        for _ in 0..iterations {
            let start = Instant::now();
            let _res = fhe_add_simulated(&ct1, &ct2);
            let elapsed = start.elapsed().as_micros() as u64;
            self.recorder.record_latency(elapsed);
        }

        self.recorder.get_metrics()
    }
}

fn generate_zk_proof_simulated(weights: &[u8], input: &[u8]) -> Vec<u8> {
    let mut sum: u8 = 0;
    for &b in weights.iter().take(100) {
        sum = sum.wrapping_add(b);
    }
    for &b in input {
        sum = sum.wrapping_add(b);
    }
    vec![sum; 32]
}

fn fhe_add_simulated(a: &[u8], b: &[u8]) -> Vec<u8> {
    a.iter().zip(b.iter()).map(|(&x, &y)| x.wrapping_add(y)).collect()
}
