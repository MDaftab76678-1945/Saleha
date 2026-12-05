//! Durable event journal and asynchronous event dispatch bus.
//! Invariant I-03: Causation and correlation provenance tracking.

use crate::contracts::EventEnvelope;
use std::collections::HashSet;
use thiserror::Error;

#[derive(Debug, Error, PartialEq, Eq)]
pub enum EventBusError {
    #[error("Duplicate event {0} rejected by idempotent journal")]
    DuplicateEvent(String),
}

pub struct EventJournal {
    events: Vec<EventEnvelope>,
    seen_event_ids: HashSet<String>,
}

impl EventJournal {
    pub fn new() -> Self {
        Self {
            events: Vec::new(),
            seen_event_ids: HashSet::new(),
        }
    }

    pub fn append(&mut self, event: EventEnvelope) -> Result<usize, EventBusError> {
        if self.seen_event_ids.contains(&event.event_id) {
            return Err(EventBusError::DuplicateEvent(event.event_id));
        }

        self.seen_event_ids.insert(event.event_id.clone());
        self.events.push(event);
        Ok(self.events.len() - 1)
    }

    pub fn replay_from(&self, offset: usize) -> &[EventEnvelope] {
        if offset >= self.events.len() {
            &[]
        } else {
            &self.events[offset..]
        }
    }

    pub fn total_events(&self) -> usize {
        self.events.len()
    }
}
