use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Mutex;
use std::time::Instant;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LatencyMetrics {
    pub count: u64,
    pub p50_micros: u64,
    pub p95_micros: u64,
    pub p99_micros: u64,
    pub min_micros: u64,
    pub max_micros: u64,
}

pub struct TelemetryRecorder {
    total_operations: AtomicU64,
    total_errors: AtomicU64,
    latencies_micros: Mutex<Vec<u64>>,
}

impl TelemetryRecorder {
    pub fn new() -> Self {
        Self {
            total_operations: AtomicU64::new(0),
            total_errors: AtomicU64::new(0),
            latencies_micros: Mutex::new(Vec::new()),
        }
    }

    /// Records an execution time in microseconds.
    pub fn record_latency(&self, duration_micros: u64) {
        self.total_operations.fetch_add(1, Ordering::Relaxed);
        let mut lats = self.latencies_micros.lock().unwrap();
        lats.push(duration_micros);
    }

    /// Records an operation error.
    pub fn record_error(&self) {
        self.total_errors.fetch_add(1, Ordering::Relaxed);
    }

    /// Times a closure and records its duration.
    pub fn time_operation<T, F>(&self, op: F) -> T
    where
        F: FnOnce() -> T,
    {
        let start = Instant::now();
        let result = op();
        let elapsed = start.elapsed().as_micros() as u64;
        self.record_latency(elapsed);
        result
    }

    /// Computes summary percentiles.
    pub fn get_metrics(&self) -> LatencyMetrics {
        let mut lats = self.latencies_micros.lock().unwrap().clone();
        if lats.is_empty() {
            return LatencyMetrics {
                count: 0,
                p50_micros: 0,
                p95_micros: 0,
                p99_micros: 0,
                min_micros: 0,
                max_micros: 0,
            };
        }

        lats.sort_unstable();
        let count = lats.len();
        let p50 = lats[(count * 50) / 100];
        let p95 = lats[((count * 95) / 100).min(count - 1)];
        let p99 = lats[((count * 99) / 100).min(count - 1)];
        let min = lats[0];
        let max = lats[count - 1];

        LatencyMetrics {
            count: count as u64,
            p50_micros: p50,
            p95_micros: p95,
            p99_micros: p99,
            min_micros: min,
            max_micros: max,
        }
    }

    pub fn total_operations(&self) -> u64 {
        self.total_operations.load(Ordering::Relaxed)
    }

    pub fn total_errors(&self) -> u64 {
        self.total_errors.load(Ordering::Relaxed)
    }
}
