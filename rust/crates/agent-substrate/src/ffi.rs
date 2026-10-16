//! C-ABI Foreign Function Interface (FFI) for Python and C++ bindings.
//! Allows sub-microsecond native execution from Python ctypes or C++ systems.

use crate::barrier_projection::SymbolicConstraintProjector;
use crate::fast_plasticity::DualWeightPlasticityEngine;
use crate::neural_ode::ContinuousWorldModel;
use agent_ipc_core::RingBuffer;
use std::slice;

/// Projects an unsafe action vector onto safe boundary hyperbox in-place.
/// Returns 1 if projection occurred, 0 otherwise.
#[no_mangle]
pub unsafe extern "C" fn substrate_project_safe_action(
    bounds_min_ptr: *const f32,
    bounds_max_ptr: *const f32,
    dim: usize,
    action_in_out: *mut f32,
    out_violation_dist: *mut f32,
) -> i32 {
    if bounds_min_ptr.is_null() || bounds_max_ptr.is_null() || action_in_out.is_null() {
        return -1;
    }

    let bounds_min = slice::from_raw_parts(bounds_min_ptr, dim);
    let bounds_max = slice::from_raw_parts(bounds_max_ptr, dim);
    let action = slice::from_raw_parts_mut(action_in_out, dim);

    let projector = SymbolicConstraintProjector::new(bounds_min.to_vec(), bounds_max.to_vec(), 0.05);
    let res = projector.project_onto_safe_manifold(action);

    action.copy_from_slice(&res.safe_action);
    if !out_violation_dist.is_null() {
        *out_violation_dist = res.barrier_violation;
    }

    if res.projected { 1 } else { 0 }
}

/// Allocates a new native continuous world model.
#[no_mangle]
pub extern "C" fn substrate_world_model_create(
    latent_dim: usize,
    action_dim: usize,
    dt: f32,
) -> *mut ContinuousWorldModel {
    Box::into_raw(Box::new(ContinuousWorldModel::new(latent_dim, action_dim, dt)))
}

/// Destroys a native continuous world model.
#[no_mangle]
pub unsafe extern "C" fn substrate_world_model_destroy(model: *mut ContinuousWorldModel) {
    if !model.is_null() {
        drop(Box::from_raw(model));
    }
}

/// Optimizes action trajectory continuous energy.
#[no_mangle]
pub unsafe extern "C" fn substrate_world_model_optimize_action(
    model: *mut ContinuousWorldModel,
    z_init_ptr: *const f32,
    z_goal_ptr: *const f32,
    horizon: usize,
    steps: usize,
    lr: f32,
    out_action: *mut f32,
    out_energy: *mut f32,
) -> i32 {
    if model.is_null() || z_init_ptr.is_null() || z_goal_ptr.is_null() || out_action.is_null() {
        return -1;
    }

    let m = &*model;
    let z_init = slice::from_raw_parts(z_init_ptr, m.latent_dim);
    let z_goal = slice::from_raw_parts(z_goal_ptr, m.latent_dim);

    let (u_opt, energy) = m.optimize_action_energy(z_init, z_goal, horizon, steps, lr, 0.01);
    let out_act_slice = slice::from_raw_parts_mut(out_action, m.action_dim);
    out_act_slice.copy_from_slice(&u_opt);

    if !out_energy.is_null() {
        *out_energy = energy;
    }
    0
}

/// Allocates a new native plasticity engine.
#[no_mangle]
pub extern "C" fn substrate_plasticity_create(
    in_dim: usize,
    out_dim: usize,
    lr_fast: f32,
) -> *mut DualWeightPlasticityEngine {
    Box::into_raw(Box::new(DualWeightPlasticityEngine::new(in_dim, out_dim, lr_fast)))
}

/// Destroys a native plasticity engine.
#[no_mangle]
pub unsafe extern "C" fn substrate_plasticity_destroy(engine: *mut DualWeightPlasticityEngine) {
    if !engine.is_null() {
        drop(Box::from_raw(engine));
    }
}

/// Updates null space projector for an existing key vector.
#[no_mangle]
pub unsafe extern "C" fn substrate_plasticity_update_null_space(
    engine: *mut DualWeightPlasticityEngine,
    z_ptr: *const f32,
) -> i32 {
    if engine.is_null() || z_ptr.is_null() {
        return -1;
    }
    let e = &mut *engine;
    let z = slice::from_raw_parts(z_ptr, e.in_dim);
    e.update_null_space_projector(z);
    0
}

/// Mutates fast weights via Orthogonal Weights Modification.
#[no_mangle]
pub unsafe extern "C" fn substrate_plasticity_update_fast_weights(
    engine: *mut DualWeightPlasticityEngine,
    z_ptr: *const f32,
    grad_ptr: *const f32,
    out_norm_proj: *mut f32,
) -> i32 {
    if engine.is_null() || z_ptr.is_null() || grad_ptr.is_null() {
        return -1;
    }
    let e = &mut *engine;
    let z = slice::from_raw_parts(z_ptr, e.in_dim);
    let grad = slice::from_raw_parts(grad_ptr, e.out_dim);
    let norm = e.update_fast_weights(z, grad);
    if !out_norm_proj.is_null() {
        *out_norm_proj = norm;
    }
    0
}

/// Performs forward pass y = (Theta_slow + W_fast) * z
#[no_mangle]
pub unsafe extern "C" fn substrate_plasticity_forward(
    engine: *mut DualWeightPlasticityEngine,
    z_ptr: *const f32,
    out_y_ptr: *mut f32,
) -> i32 {
    if engine.is_null() || z_ptr.is_null() || out_y_ptr.is_null() {
        return -1;
    }
    let e = &*engine;
    let z = slice::from_raw_parts(z_ptr, e.in_dim);
    let out_y = slice::from_raw_parts_mut(out_y_ptr, e.out_dim);
    e.compute_forward(z, out_y);
    0
}

/// Consolidates fast weights into structural slow weights.
#[no_mangle]
pub unsafe extern "C" fn substrate_plasticity_consolidate(
    engine: *mut DualWeightPlasticityEngine,
    decay_fast: f32,
) -> i32 {
    if engine.is_null() {
        return -1;
    }
    let e = &mut *engine;
    e.sleep_wake_consolidation(decay_fast);
    0
}

// ══════════════════════════════════════════════════════════════════════════
// Lock-Free Single-Producer Single-Consumer (SPSC) Ring Buffer C-ABI
// ══════════════════════════════════════════════════════════════════════════

#[repr(C)]
#[derive(Clone, Copy)]
pub struct RingBufferPacket {
    pub topic: u32,
    pub length: u32,
    pub data: [u8; 256],
}

pub struct NativeSPSCQueue {
    pub inner: RingBuffer<RingBufferPacket>,
}

/// Creates a new native lock-free SPSC ring buffer.
/// Capacity must be a power of 2 (e.g. 64, 128, 256, 512, 1024, 2048).
#[no_mangle]
pub extern "C" fn substrate_ring_buffer_create(capacity: usize) -> *mut NativeSPSCQueue {
    let cap = if capacity > 1 && capacity.is_power_of_two() {
        capacity
    } else {
        capacity.next_power_of_two().max(64)
    };
    Box::into_raw(Box::new(NativeSPSCQueue {
        inner: RingBuffer::new(cap),
    }))
}

/// Destroys a native lock-free SPSC ring buffer.
#[no_mangle]
pub unsafe extern "C" fn substrate_ring_buffer_destroy(queue: *mut NativeSPSCQueue) {
    if !queue.is_null() {
        drop(Box::from_raw(queue));
    }
}

/// Pushes a message into the ring buffer.
/// Returns 0 on success, -1 if buffer is full, -2 on invalid arguments.
#[no_mangle]
pub unsafe extern "C" fn substrate_ring_buffer_push(
    queue: *mut NativeSPSCQueue,
    topic: u32,
    data_ptr: *const u8,
    data_len: usize,
) -> i32 {
    if queue.is_null() {
        return -2;
    }
    let q = &*queue;
    let mut packet = RingBufferPacket {
        topic,
        length: data_len.min(256) as u32,
        data: [0u8; 256],
    };
    if !data_ptr.is_null() && data_len > 0 {
        let copy_len = data_len.min(256);
        let src = slice::from_raw_parts(data_ptr, copy_len);
        packet.data[..copy_len].copy_from_slice(src);
    }
    match q.inner.push(packet) {
        Ok(_) => 0,
        Err(_) => -1, // Buffer full
    }
}

/// Pops a message from the ring buffer.
/// Returns 0 on success, -1 if buffer is empty, -2 on invalid arguments.
#[no_mangle]
pub unsafe extern "C" fn substrate_ring_buffer_pop(
    queue: *mut NativeSPSCQueue,
    out_topic: *mut u32,
    out_data: *mut u8,
    max_len: usize,
    out_len: *mut usize,
) -> i32 {
    if queue.is_null() {
        return -2;
    }
    let q = &*queue;
    match q.inner.pop() {
        Some(packet) => {
            if !out_topic.is_null() {
                *out_topic = packet.topic;
            }
            let copy_len = (packet.length as usize).min(max_len);
            if !out_data.is_null() && copy_len > 0 {
                let dst = slice::from_raw_parts_mut(out_data, copy_len);
                dst.copy_from_slice(&packet.data[..copy_len]);
            }
            if !out_len.is_null() {
                *out_len = packet.length as usize;
            }
            0
        }
        None => -1, // Empty
    }
}

/// Returns the current number of messages in the ring buffer.
#[no_mangle]
pub unsafe extern "C" fn substrate_ring_buffer_len(queue: *const NativeSPSCQueue) -> usize {
    if queue.is_null() {
        return 0;
    }
    (*queue).inner.len()
}

/// Returns the capacity of the ring buffer.
#[no_mangle]
pub unsafe extern "C" fn substrate_ring_buffer_capacity(queue: *const NativeSPSCQueue) -> usize {
    if queue.is_null() {
        return 0;
    }
    (*queue).inner.capacity()
}

/// Computes the geodesic distance between two 16-D Poincare vectors.
#[no_mangle]
pub unsafe extern "C" fn substrate_poincare_distance(
    u_ptr: *const f32,
    v_ptr: *const f32,
) -> f32 {
    if u_ptr.is_null() || v_ptr.is_null() {
        return f32::NAN;
    }
    let u_slice = slice::from_raw_parts(u_ptr, crate::poincare::HYPERBOLIC_DIM);
    let v_slice = slice::from_raw_parts(v_ptr, crate::poincare::HYPERBOLIC_DIM);
    let u = crate::poincare::PoincareVector::from_slice(u_slice);
    let v = crate::poincare::PoincareVector::from_slice(v_slice);
    u.distance(&v)
}

/// Computes Mobius gyrovector addition u ⊕ v in 16-D Poincare space.
#[no_mangle]
pub unsafe extern "C" fn substrate_poincare_mobius_add(
    u_ptr: *const f32,
    v_ptr: *const f32,
    out_ptr: *mut f32,
) -> i32 {
    if u_ptr.is_null() || v_ptr.is_null() || out_ptr.is_null() {
        return -1;
    }
    let u_slice = slice::from_raw_parts(u_ptr, crate::poincare::HYPERBOLIC_DIM);
    let v_slice = slice::from_raw_parts(v_ptr, crate::poincare::HYPERBOLIC_DIM);
    let u = crate::poincare::PoincareVector::from_slice(u_slice);
    let v = crate::poincare::PoincareVector::from_slice(v_slice);
    let result = u.mobius_add(&v);
    let out_slice = slice::from_raw_parts_mut(out_ptr, crate::poincare::HYPERBOLIC_DIM);
    out_slice.copy_from_slice(&result.coords);
    0
}
