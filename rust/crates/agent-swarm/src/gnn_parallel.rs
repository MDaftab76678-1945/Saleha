use ndarray::{Array1, Array2, Axis};

/// High-Performance GNN Message Passing
pub struct ParallelGNN {
    pub node_features: Array2<f64>,
    pub adjacency_matrix: Array2<f64>,
}

impl ParallelGNN {
    pub fn new(features: Array2<f64>, adj: Array2<f64>) -> Self {
        Self {
            node_features: features,
            adjacency_matrix: adj,
        }
    }

    /// Graph Convolutional Network (GCN) Message Passing Step
    pub fn message_passing_step(&mut self) {
        let n_nodes = self.adjacency_matrix.shape()[0];
        let n_features = self.node_features.shape()[1];
        let mut updated = Array2::<f64>::zeros((n_nodes, n_features));

        for (i, row) in self.adjacency_matrix.axis_iter(Axis(0)).enumerate() {
            let mut acc = Array1::<f64>::zeros(n_features);
            for (j, &weight) in row.iter().enumerate() {
                if weight != 0.0 {
                    let feat = self.node_features.row(j);
                    acc = acc + (&feat * weight);
                }
            }
            // ReLU activation
            for f in 0..n_features {
                updated[[i, f]] = acc[f].max(0.0);
            }
        }

        self.node_features = updated;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_gnn_message_passing() {
        let features = Array2::from_shape_vec((2, 2), vec![1.0, -0.5, 0.5, 2.0]).unwrap();
        let adj = Array2::from_shape_vec((2, 2), vec![1.0, 0.5, 0.5, 1.0]).unwrap();

        let mut gnn = ParallelGNN::new(features, adj);
        gnn.message_passing_step();

        assert_eq!(gnn.node_features.shape(), &[2, 2]);
        // ReLU should make all values >= 0.0
        for val in gnn.node_features.iter() {
            assert!(*val >= 0.0);
        }
    }
}
