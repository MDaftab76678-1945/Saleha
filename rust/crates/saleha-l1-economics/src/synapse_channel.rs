use anyhow::Result;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct SynapseChannelState {
    pub channel_id: String,
    pub agent_a_did: String,
    pub agent_b_did: String,
    pub balance_a: u64,
    pub balance_b: u64,
    pub nonce: u64,
    pub total_volume: u64,
}

pub struct SynapseM2MEngine {
    active_channels: HashMap<String, SynapseChannelState>,
}

impl SynapseM2MEngine {
    pub fn new() -> Self {
        Self {
            active_channels: HashMap::new(),
        }
    }

    pub async fn open_channel(
        &mut self,
        agent_a: &str,
        agent_b: &str,
        initial_deposit_a: u64,
        initial_deposit_b: u64,
    ) -> Result<String> {
        let channel_id = format!("synapse_{}_{}", agent_a, agent_b);

        let state = SynapseChannelState {
            channel_id: channel_id.clone(),
            agent_a_did: agent_a.to_string(),
            agent_b_did: agent_b.to_string(),
            balance_a: initial_deposit_a,
            balance_b: initial_deposit_b,
            nonce: 0,
            total_volume: 0,
        };

        self.active_channels.insert(channel_id.clone(), state);
        Ok(channel_id)
    }

    pub async fn execute_micro_payment(
        &mut self,
        channel_id: &str,
        from_a_to_b: bool,
        amount: u64,
    ) -> Result<()> {
        let state = self.active_channels.get_mut(channel_id)
            .ok_or_else(|| anyhow::anyhow!("Channel not found: {}", channel_id))?;

        if from_a_to_b {
            if state.balance_a < amount {
                anyhow::bail!("Insufficient balance in party A for payment of {}", amount);
            }
            state.balance_a -= amount;
            state.balance_b += amount;
        } else {
            if state.balance_b < amount {
                anyhow::bail!("Insufficient balance in party B for payment of {}", amount);
            }
            state.balance_b -= amount;
            state.balance_a += amount;
        }

        state.nonce += 1;
        state.total_volume += amount;
        Ok(())
    }

    pub async fn settle_and_close_channel(&mut self, channel_id: &str) -> Result<(u64, u64)> {
        let state = self.active_channels.remove(channel_id)
            .ok_or_else(|| anyhow::anyhow!("Channel not found"))?;
        Ok((state.balance_a, state.balance_b))
    }

    pub fn get_channel_state(&self, channel_id: &str) -> Option<&SynapseChannelState> {
        self.active_channels.get(channel_id)
    }
}
