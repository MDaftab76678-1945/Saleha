use anyhow::Result;
use std::sync::Mutex;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReflexState {
    pub is_safe: bool,
    pub threat_vector: f32,
    pub spike_trains: Vec<u32>,
}

#[allow(async_fn_in_trait)]
pub trait NeuromorphicReflex: Send + Sync {
    async fn check_safety_reflex(&self, raw_input: &[u8]) -> Result<ReflexState>;
}

// Leaky Integrate-and-Fire (LIF) Neuron Mathematical Model
#[derive(Debug, Clone)]
pub struct LIFNeuron {
    pub membrane_potential: f32,
    pub threshold: f32,
    pub decay: f32,
}

impl LIFNeuron {
    pub fn new(threshold: f32, decay: f32) -> Self {
        Self {
            membrane_potential: 0.0,
            threshold,
            decay,
        }
    }

    pub fn step(&mut self, input_current: f32) -> bool {
        self.membrane_potential = self.membrane_potential * self.decay + input_current;
        if self.membrane_potential >= self.threshold {
            self.membrane_potential = 0.0; // Spike and reset
            true
        } else {
            false
        }
    }

    pub fn reset(&mut self) {
        self.membrane_potential = 0.0;
    }
}

pub struct NeuromorphicEngine {
    neurons: Mutex<Vec<LIFNeuron>>,
}

impl NeuromorphicEngine {
    pub fn new(num_neurons: usize) -> Self {
        let neurons = (0..num_neurons)
            .map(|i| {
                // Stagger thresholds slightly to simulate diverse neuronal response
                let thresh = 0.8 + ((i % 5) as f32) * 0.1;
                LIFNeuron::new(thresh, 0.9)
            })
            .collect();
        Self {
            neurons: Mutex::new(neurons),
        }
    }

    pub fn reset(&self) {
        let mut neurons = self.neurons.lock().unwrap();
        for n in neurons.iter_mut() {
            n.reset();
        }
    }
}

impl NeuromorphicReflex for NeuromorphicEngine {
    async fn check_safety_reflex(&self, raw_input: &[u8]) -> Result<ReflexState> {
        if raw_input.is_empty() {
            return Ok(ReflexState {
                is_safe: true,
                threat_vector: 0.0,
                spike_trains: vec![],
            });
        }

        let mut neurons = self.neurons.lock().unwrap();
        let num_neurons = neurons.len();
        if num_neurons == 0 {
            return Ok(ReflexState {
                is_safe: true,
                threat_vector: 0.0,
                spike_trains: vec![],
            });
        }

        let mut spike_counts_per_neuron = vec![0u32; num_neurons];
        let mut total_spikes: u32 = 0;

        // Process bytes through the neuromorphic layer
        for &byte in raw_input {
            let current = byte as f32 / 255.0;
            for (idx, neuron) in neurons.iter_mut().enumerate() {
                if neuron.step(current) {
                    spike_counts_per_neuron[idx] += 1;
                    total_spikes += 1;
                }
            }
        }

        // Threat vector: ratio of actual spikes to maximum possible spikes
        let max_possible_spikes = (num_neurons * raw_input.len()) as f32;
        let threat_vector = if max_possible_spikes > 0.0 {
            (total_spikes as f32) / max_possible_spikes
        } else {
            0.0
        };

        // Safety threshold: if spike density exceeds 0.75, signal reflex anomaly
        let is_safe = threat_vector < 0.75;

        Ok(ReflexState {
            is_safe,
            threat_vector,
            spike_trains: spike_counts_per_neuron,
        })
    }
}
