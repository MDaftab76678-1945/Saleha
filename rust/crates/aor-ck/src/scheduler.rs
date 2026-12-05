//! Dependency-aware Task Scheduler with Cycle Detection, Fencing Leases, and Priority Scoring.

use crate::contracts::{Capability, TaskId, TaskSpec};
use std::collections::{HashMap, HashSet};
use thiserror::Error;

#[derive(Debug, Error, PartialEq, Eq)]
pub enum SchedulerError {
    #[error("Dependency cycle detected involving task {0}")]
    DependencyCycle(TaskId),
    #[error("Task {0} not found")]
    TaskNotFound(TaskId),
    #[error("Stale lease: fencing token {provided} does not match active {current}")]
    StaleFencingToken { provided: u64, current: u64 },
    #[error("Task {0} is already leased")]
    AlreadyLeased(TaskId),
    #[error("Lease for task {0} has expired")]
    LeaseExpired(TaskId),
}

#[derive(Debug, Clone)]
pub struct TaskLease {
    pub task_id: TaskId,
    pub worker_id: String,
    pub fencing_token: u64,
    pub expires_at: u64,
}

pub struct DependencyScheduler {
    tasks: HashMap<TaskId, TaskSpec>,
    completed_tasks: HashSet<TaskId>,
    failed_tasks: HashSet<TaskId>,
    dead_letter_queue: Vec<TaskId>,
    leases: HashMap<TaskId, TaskLease>,
    next_fencing_token: u64,
}

impl DependencyScheduler {
    pub fn new() -> Self {
        Self {
            tasks: HashMap::new(),
            completed_tasks: HashSet::new(),
            failed_tasks: HashSet::new(),
            dead_letter_queue: Vec::new(),
            leases: HashMap::new(),
            next_fencing_token: 1,
        }
    }

    pub fn submit_task(&mut self, spec: TaskSpec) -> Result<(), SchedulerError> {
        // Cycle detection check
        self.detect_cycle(&spec.task_id, &spec.dependencies)?;
        self.tasks.insert(spec.task_id.clone(), spec);
        Ok(())
    }

    fn detect_cycle(&self, new_id: &TaskId, dependencies: &[TaskId]) -> Result<(), SchedulerError> {
        let mut visited = HashSet::new();
        let mut stack = Vec::new();

        for dep in dependencies {
            stack.push(dep.clone());
        }

        while let Some(curr) = stack.pop() {
            if &curr == new_id {
                return Err(SchedulerError::DependencyCycle(new_id.clone()));
            }
            if visited.insert(curr.clone()) {
                if let Some(dep_spec) = self.tasks.get(&curr) {
                    for next_dep in &dep_spec.dependencies {
                        stack.push(next_dep.clone());
                    }
                }
            }
        }
        Ok(())
    }

    pub fn is_eligible(&self, task_id: &TaskId, available_capabilities: &[Capability], current_budget: u64) -> bool {
        let spec = match self.tasks.get(task_id) {
            Some(s) => s,
            None => return false,
        };

        // 1. Dependencies must all be completed
        for dep in &spec.dependencies {
            if !self.completed_tasks.contains(dep) {
                return false;
            }
        }

        // 2. Required capabilities must be present
        for req in &spec.required_capabilities {
            if !available_capabilities.contains(req) {
                return false;
            }
        }

        // 3. Budget available
        if spec.budget > current_budget {
            return false;
        }

        // 4. Must not be currently leased or already completed
        !self.leases.contains_key(task_id) && !self.completed_tasks.contains(task_id)
    }

    pub fn compute_priority_score(&self, task_id: &TaskId, value: f64, resource_cost: f64, risk: f64) -> f64 {
        let spec = match self.tasks.get(task_id) {
            Some(s) => s,
            None => return 0.0,
        };

        let w1 = 0.35; // Priority
        let w2 = 0.25; // Value
        let w3 = 0.20; // Dependency impact
        let w4 = 0.10; // Resource cost penalty
        let w5 = 0.10; // Risk penalty

        // Count how many uncompleted tasks depend on this task
        let dep_impact = self
            .tasks
            .values()
            .filter(|t| t.dependencies.contains(task_id) && !self.completed_tasks.contains(&t.task_id))
            .count() as f64;

        (w1 * spec.priority as f64) + (w2 * value) + (w3 * dep_impact) - (w4 * resource_cost) - (w5 * risk)
    }

    pub fn claim_task_lease(
        &mut self,
        task_id: &TaskId,
        worker_id: &str,
        duration_ms: u64,
        current_time: u64,
    ) -> Result<TaskLease, SchedulerError> {
        if !self.tasks.contains_key(task_id) {
            return Err(SchedulerError::TaskNotFound(task_id.clone()));
        }

        if let Some(existing) = self.leases.get(task_id) {
            if existing.expires_at > current_time {
                return Err(SchedulerError::AlreadyLeased(task_id.clone()));
            }
        }

        let fencing_token = self.next_fencing_token;
        self.next_fencing_token += 1;

        let lease = TaskLease {
            task_id: task_id.clone(),
            worker_id: worker_id.to_string(),
            fencing_token,
            expires_at: current_time + duration_ms,
        };

        self.leases.insert(task_id.clone(), lease.clone());
        Ok(lease)
    }

    pub fn complete_task_with_lease(
        &mut self,
        task_id: &TaskId,
        fencing_token: u64,
        current_time: u64,
    ) -> Result<(), SchedulerError> {
        let lease = self
            .leases
            .get(task_id)
            .ok_or_else(|| SchedulerError::TaskNotFound(task_id.clone()))?;

        if lease.fencing_token != fencing_token {
            return Err(SchedulerError::StaleFencingToken {
                provided: fencing_token,
                current: lease.fencing_token,
            });
        }

        if lease.expires_at < current_time {
            return Err(SchedulerError::LeaseExpired(task_id.clone()));
        }

        self.leases.remove(task_id);
        self.completed_tasks.insert(task_id.clone());
        Ok(())
    }

    pub fn mark_task_failed(&mut self, task_id: &TaskId) {
        self.leases.remove(task_id);
        self.failed_tasks.insert(task_id.clone());
        self.dead_letter_queue.push(task_id.clone());
    }

    pub fn is_completed(&self, task_id: &TaskId) -> bool {
        self.completed_tasks.contains(task_id)
    }
}
