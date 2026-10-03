#include "common/lockfree_ring_buffer.hpp"
#include <iostream>
#include <thread>
#include <cstdint>
#include <cassert>

int main() {
    std::cout << "=== SALEHA C++20 NATIVE LOCK-FREE SPSC RING BUFFER TEST ===" << std::endl;
    
    saleha::concurrent::SPSCRingBuffer<uint64_t, 1024> buffer;
    assert(buffer.empty());
    assert(buffer.size() == 0);
    
    // Basic push/pop
    assert(buffer.try_push(42));
    assert(buffer.try_push(99));
    assert(!buffer.empty());
    assert(buffer.size() == 2);
    
    uint64_t v1 = 0;
    assert(buffer.try_pop(v1) && v1 == 42);
    uint64_t v2 = 0;
    assert(buffer.try_pop(v2) && v2 == 99);
    assert(buffer.empty());
    
    // Multi-threaded Producer-Consumer benchmark
    constexpr uint64_t TOTAL_MESSAGES = 500'000;
    
    std::thread producer([&buffer]() {
        for (uint64_t i = 0; i < TOTAL_MESSAGES; ++i) {
            buffer.push(i);
        }
    });
    
    std::thread consumer([&buffer]() {
        for (uint64_t i = 0; i < TOTAL_MESSAGES; ++i) {
            uint64_t val = buffer.pop();
            assert(val == i);
        }
    });
    
    producer.join();
    consumer.join();
    
    std::cout << "SUCCESS: 500,000 zero-allocation messages passed through lock-free SPSC buffer!" << std::endl;
    std::cout << "Cache line size: " << saleha::concurrent::CACHE_LINE_SIZE << " bytes (Zero false-sharing)" << std::endl;
    return 0;
}
