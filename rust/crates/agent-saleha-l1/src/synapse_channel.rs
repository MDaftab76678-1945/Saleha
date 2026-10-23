use agent_crypto::channel_cipher::SharedKeyCipher;
use anyhow::Result;
use std::collections::HashMap;

/// Synapse channel for M2M micro-payments.
///
/// Balances are sealed blobs under the engine's key (SHAKE-256 stream
/// cipher plus MAC -- `agent_crypto::SharedKeyCipher`). Settlement opens
/// both sides, combines them in the clear inside the engine, and re-seals:
/// there is no homomorphic encryption here, and the engine holds the key.
pub struct SynapseChannel {
    pub id: String,
    pub agent_a: String,
    pub agent_b: String,
    pub sealed_balance_a: Vec<u8>,
    pub sealed_balance_b: Vec<u8>,
    pub nonce: u64,
}

pub struct SynapseM2MEngine {
    channels: HashMap<String, SynapseChannel>,
    cipher: SharedKeyCipher,
}

impl SynapseM2MEngine {
    /// Engine with a fresh OS-random key.
    pub fn new() -> Result<Self> {
        Ok(Self::with_cipher(SharedKeyCipher::generate()?))
    }

    /// Engine with an explicit key (tests and callers managing their own
    /// key material).
    pub fn with_cipher(cipher: SharedKeyCipher) -> Self {
        Self {
            channels: HashMap::new(),
            cipher,
        }
    }

    pub fn open_channel(
        &mut self,
        id: &str,
        agent_a: &str,
        agent_b: &str,
        deposit_a: u64,
        deposit_b: u64,
    ) -> Result<()> {
        let channel = SynapseChannel {
            id: id.to_string(),
            agent_a: agent_a.to_string(),
            agent_b: agent_b.to_string(),
            sealed_balance_a: self.cipher.seal(deposit_a)?,
            sealed_balance_b: self.cipher.seal(deposit_b)?,
            nonce: 0,
        };
        self.channels.insert(id.to_string(), channel);
        println!(
            "[Synapse] Channel {} opened: {} <-> {}",
            id, agent_a, agent_b
        );
        Ok(())
    }

    pub fn execute_payment(&mut self, channel_id: &str, amount: u64, from_a: bool) -> Result<()> {
        let sealed_amount = self.cipher.seal(amount)?;
        let channel = self
            .channels
            .get_mut(channel_id)
            .ok_or_else(|| anyhow::anyhow!("Channel not found"))?;

        if from_a {
            channel.sealed_balance_a = self
                .cipher
                .subtract(&channel.sealed_balance_a, &sealed_amount)?;
            channel.sealed_balance_b =
                self.cipher.add(&channel.sealed_balance_b, &sealed_amount)?;
        } else {
            channel.sealed_balance_b = self
                .cipher
                .subtract(&channel.sealed_balance_b, &sealed_amount)?;
            channel.sealed_balance_a =
                self.cipher.add(&channel.sealed_balance_a, &sealed_amount)?;
        }

        channel.nonce += 1;
        println!(
            "[Synapse] Payment of {} $NEX settled in channel {}",
            amount, channel_id
        );
        Ok(())
    }

    pub fn get_balances(&self, channel_id: &str) -> Result<(u64, u64)> {
        let channel = self
            .channels
            .get(channel_id)
            .ok_or_else(|| anyhow::anyhow!("Channel not found"))?;
        Ok((
            self.cipher.open(&channel.sealed_balance_a)?,
            self.cipher.open(&channel.sealed_balance_b)?,
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn engine() -> SynapseM2MEngine {
        SynapseM2MEngine::with_cipher(SharedKeyCipher::with_key([9u8; 32]))
    }

    #[test]
    fn deposits_open_back_as_they_were() {
        let mut e = engine();
        e.open_channel("c1", "agent-a", "agent-b", 100, 50)
            .expect("open");
        assert_eq!(e.get_balances("c1").expect("balances"), (100, 50));
    }

    #[test]
    fn a_payment_moves_funds_from_a_to_b() {
        let mut e = engine();
        e.open_channel("c1", "agent-a", "agent-b", 100, 50)
            .expect("open");
        e.execute_payment("c1", 30, true).expect("pay");
        assert_eq!(e.get_balances("c1").expect("balances"), (70, 80));
        e.execute_payment("c1", 20, false).expect("pay");
        assert_eq!(e.get_balances("c1").expect("balances"), (90, 60));
    }

    #[test]
    fn balances_are_really_sealed_not_plaintext() {
        let mut e = engine();
        e.open_channel("c1", "agent-a", "agent-b", 100, 50)
            .expect("open");
        let stored = &e.channels.get("c1").expect("channel").sealed_balance_a;
        assert_eq!(stored.len(), 48);
        // The deposit bytes themselves must not appear in the stored blob.
        let mut deposit_le = 100u64.to_le_bytes().to_vec();
        deposit_le.resize(16, 0); // nonce (8 zeros from counter 0) + plaintext
        assert_ne!(&stored[..16], deposit_le.as_slice());
        assert_ne!(&stored[8..16], &100u64.to_le_bytes());
    }

    #[test]
    fn a_tampered_balance_blob_fails_loudly() {
        let mut e = engine();
        e.open_channel("c1", "agent-a", "agent-b", 100, 50)
            .expect("open");
        e.channels.get_mut("c1").expect("channel").sealed_balance_a[20] ^= 0x01;
        assert!(e.get_balances("c1").is_err());
    }

    #[test]
    fn an_unknown_channel_is_an_error() {
        let mut e = engine();
        assert!(e.get_balances("missing").is_err());
        assert!(e.execute_payment("missing", 1, true).is_err());
    }
}
