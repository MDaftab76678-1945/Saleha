use std::cell::UnsafeCell;
use std::mem::MaybeUninit;
use std::ops::{Deref, DerefMut};
use std::sync::atomic::{AtomicUsize, Ordering};

/// Cache-line padding wrapper (64 bytes on x86_64 and modern architectures).
/// Prevents cache-line ping-pong (false sharing) between producer and consumer cores.
#[repr(align(64))]
pub struct CachePadded<T> {
    value: T,
}

impl<T> CachePadded<T> {
    pub const fn new(value: T) -> Self {
        Self { value }
    }
}

impl<T> Deref for CachePadded<T> {
    type Target = T;
    #[inline]
    fn deref(&self) -> &Self::Target {
        &self.value
    }
}

impl<T> DerefMut for CachePadded<T> {
    #[inline]
    fn deref_mut(&mut self) -> &mut Self::Target {
        &mut self.value
    }
}

/// A lock-free Single-Producer Single-Consumer (SPSC) Ring Buffer.
/// Optimized for ultra-low-latency inter-agent and inter-thread IPC.
///
/// Properties:
/// - Zero heap allocations during operation
/// - Cache-line aligned head and tail indices
/// - Release-Acquire hardware memory fences for CPU pipeline safety
/// - Sound uninitialized memory handling via `MaybeUninit`
pub struct RingBuffer<T> {
    buffer: Box<[UnsafeCell<MaybeUninit<T>>]>,
    capacity: usize,
    mask: usize,
    head: CachePadded<AtomicUsize>, // Written by Producer, Read by Consumer
    tail: CachePadded<AtomicUsize>, // Written by Consumer, Read by Producer
}

unsafe impl<T: Send> Send for RingBuffer<T> {}
unsafe impl<T: Send> Sync for RingBuffer<T> {}

impl<T> RingBuffer<T> {
    /// Creates a new RingBuffer. Capacity must be a power of 2.
    pub fn new(capacity: usize) -> Self {
        assert!(capacity > 1, "Capacity must be greater than 1");
        assert!(capacity.is_power_of_two(), "Capacity must be a power of 2");

        let mut v: Vec<UnsafeCell<MaybeUninit<T>>> = Vec::with_capacity(capacity);
        for _ in 0..capacity {
            v.push(UnsafeCell::new(MaybeUninit::uninit()));
        }

        Self {
            buffer: v.into_boxed_slice(),
            capacity,
            mask: capacity - 1,
            head: CachePadded::new(AtomicUsize::new(0)),
            tail: CachePadded::new(AtomicUsize::new(0)),
        }
    }

    /// Pushes an item into the buffer. Returns Err(value) if full.
    /// MUST only be called by the Single Producer.
    #[inline]
    pub fn push(&self, value: T) -> Result<(), T> {
        let head = self.head.load(Ordering::Relaxed);
        let tail = self.tail.load(Ordering::Acquire);

        if head.wrapping_sub(tail) >= self.capacity {
            return Err(value); // Full
        }

        let idx = head & self.mask;
        unsafe {
            let slot = &mut *self.buffer.get_unchecked(idx).get();
            slot.write(value);
        }

        self.head.store(head.wrapping_add(1), Ordering::Release);
        Ok(())
    }

    /// Pops an item from the buffer. Returns None if empty.
    /// MUST only be called by the Single Consumer.
    #[inline]
    pub fn pop(&self) -> Option<T> {
        let tail = self.tail.load(Ordering::Relaxed);
        let head = self.head.load(Ordering::Acquire);

        if tail == head {
            return None; // Empty
        }

        let idx = tail & self.mask;
        let value = unsafe {
            let slot = &mut *self.buffer.get_unchecked(idx).get();
            slot.assume_init_read()
        };

        self.tail.store(tail.wrapping_add(1), Ordering::Release);
        Some(value)
    }

    /// Returns the number of items currently in the buffer.
    #[inline]
    pub fn len(&self) -> usize {
        let head = self.head.load(Ordering::Acquire);
        let tail = self.tail.load(Ordering::Acquire);
        head.wrapping_sub(tail)
    }

    /// Returns true if empty.
    #[inline]
    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }

    /// Returns the buffer capacity.
    #[inline]
    pub fn capacity(&self) -> usize {
        self.capacity
    }
}

impl<T> Drop for RingBuffer<T> {
    fn drop(&mut self) {
        // Safely drop any remaining initialized items
        while self.pop().is_some() {}
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::AtomicU32;
    use std::sync::Arc;
    use std::thread;

    #[test]
    fn test_basic_push_pop() {
        let rb = RingBuffer::new(4);
        assert!(rb.is_empty());
        assert_eq!(rb.len(), 0);

        assert!(rb.push(10).is_ok());
        assert!(rb.push(20).is_ok());
        assert!(rb.push(30).is_ok());
        assert!(rb.push(40).is_ok());

        // Full: 5th push fails
        assert_eq!(rb.push(50), Err(50));
        assert_eq!(rb.len(), 4);

        assert_eq!(rb.pop(), Some(10));
        assert_eq!(rb.pop(), Some(20));
        assert_eq!(rb.len(), 2);

        assert!(rb.push(50).is_ok());
        assert_eq!(rb.pop(), Some(30));
        assert_eq!(rb.pop(), Some(40));
        assert_eq!(rb.pop(), Some(50));
        assert_eq!(rb.pop(), None);
        assert!(rb.is_empty());
    }

    #[test]
    fn test_threaded_spsc_stress() {
        let rb = Arc::new(RingBuffer::<u64>::new(1024));
        let rb_consumer = Arc::clone(&rb);
        let num_items: u64 = 200_000;

        let producer = thread::spawn(move || {
            for i in 0..num_items {
                let mut val = i;
                loop {
                    match rb.push(val) {
                        Ok(()) => break,
                        Err(returned) => {
                            val = returned;
                            std::hint::spin_loop();
                        }
                    }
                }
            }
        });

        let consumer = thread::spawn(move || {
            let mut received = 0;
            while received < num_items {
                if let Some(val) = rb_consumer.pop() {
                    assert_eq!(val, received, "FIFO ordering broken!");
                    received += 1;
                } else {
                    std::hint::spin_loop();
                }
            }
            received
        });

        producer.join().expect("Producer panicked");
        let consumed = consumer.join().expect("Consumer panicked");
        assert_eq!(consumed, num_items);
    }

    struct DropTracker(Arc<AtomicU32>);
    impl Drop for DropTracker {
        fn drop(&mut self) {
            self.0.fetch_add(1, Ordering::SeqCst);
        }
    }

    #[test]
    fn test_drop_cleanup_prevents_leaks() {
        let counter = Arc::new(AtomicU32::new(0));
        {
            let rb = RingBuffer::new(8);
            for _ in 0..5 {
                assert!(rb.push(DropTracker(Arc::clone(&counter))).is_ok());
            }
            assert_eq!(counter.load(Ordering::SeqCst), 0);
            // Dropping 2 items manually
            assert!(rb.pop().is_some());
            assert!(rb.pop().is_some());
            assert_eq!(counter.load(Ordering::SeqCst), 2);
            // Remaining 3 items will be dropped when `rb` goes out of scope
        }
        assert_eq!(counter.load(Ordering::SeqCst), 5);
    }
}
