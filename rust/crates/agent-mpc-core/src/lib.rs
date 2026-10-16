pub mod secret_sharing;

pub use secret_sharing::{
    MPCFederatedLearner, SecretShare, ShamirSecretSharing,
};

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_shamir_split_and_reconstruct() {
        let sss = ShamirSecretSharing::new(3, 5);
        let secret = 42.0;
        let shares = sss.split(secret);
        assert_eq!(shares.len(), 5);

        // Reconstruct with exact threshold (3 shares)
        let subset = &shares[0..3];
        let reconstructed = sss.reconstruct(subset);
        assert!((reconstructed - secret).abs() < 1e-4, "Reconstructed {} vs expected {}", reconstructed, secret);

        // Reconstruct with another combination of 3 shares
        let subset2 = vec![shares[1].clone(), shares[3].clone(), shares[4].clone()];
        let reconstructed2 = sss.reconstruct(&subset2);
        assert!((reconstructed2 - secret).abs() < 1e-4, "Reconstructed {} vs expected {}", reconstructed2, secret);
    }

    #[test]
    fn test_mpc_federated_aggregation() {
        let mut learner = MPCFederatedLearner::new(3, 5);
        let sss = ShamirSecretSharing::new(3, 5);

        // Assume party 1, 2, 3 submit shares of their gradients
        let g1 = 10.0;
        let shares1 = sss.split(g1);
        learner.submit_local_gradient(shares1[0].party_id, vec![shares1[0].share_value]);
        learner.submit_local_gradient(shares1[1].party_id, vec![shares1[1].share_value]);
        learner.submit_local_gradient(shares1[2].party_id, vec![shares1[2].share_value]);

        let global = learner.compute_global_gradient();
        assert_eq!(global.len(), 1);
        assert!((global[0] - g1).abs() < 1e-4);
    }
}
