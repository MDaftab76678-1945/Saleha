cmake_minimum_required(VERSION 3.20)
project(saleha-cpp LANGUAGES CXX)

# ─── C++23 Standard (MSVC 19.3x+, Clang 16+, GCC 13+) ───
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# ─── Compiler Flags ───
if(MSVC)
    # /O2 conflicts with the /RTC1 that CMake puts in the MSVC Debug flags (D8016),
    # so enable optimization only outside Debug; Debug builds keep /Od /RTC1.
    add_compile_options(/std:c++latest /EHsc $<$<NOT:$<CONFIG:Debug>>:/O2> /permissive- /wd4324 /wd4100 /wd4189)
else()
    add_compile_options(-std=c++23 -Wall -Wextra -Wpedantic -O3)
endif()

# ─── Optional CUDA Support ───
include(CheckLanguage)
check_language(CUDA)
if(CMAKE_CUDA_COMPILER)
    enable_language(CUDA)
    find_package(CUDAToolkit QUIET)
    message(STATUS "CUDA Toolkit found: ${CUDAToolkit_VERSION}")
else()
    message(STATUS "CUDA compiler not found. Building CPU-only SIMD targets.")
endif()

find_package(Threads REQUIRED)

# ─── Common Header-Only / Interface Library ───
add_library(saleha_common INTERFACE)
target_include_directories(saleha_common INTERFACE
    ${CMAKE_CURRENT_SOURCE_DIR}/common
    ${CMAKE_CURRENT_SOURCE_DIR}/common/include
)
target_link_libraries(saleha_common INTERFACE Threads::Threads)

# ─── SNN Engine Library (Static & Shared DLL) ───
add_library(saleha_snn STATIC
    snn_engine/src/snn_engine.cpp
)
target_include_directories(saleha_snn PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/snn_engine/include
)
target_link_libraries(saleha_snn PUBLIC saleha_common)

add_library(saleha_snn_shared SHARED
    snn_engine/src/snn_engine.cpp
)
target_include_directories(saleha_snn_shared PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/snn_engine/include
)
target_link_libraries(saleha_snn_shared PUBLIC saleha_common)
set_target_properties(saleha_snn_shared PROPERTIES OUTPUT_NAME "saleha_snn")


# ─── Consensus (PBFT) Library (Static & Shared DLL) ───
add_library(saleha_consensus STATIC
    consensus/src/pbft.cpp
)
target_include_directories(saleha_consensus PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/consensus/include
)
target_link_libraries(saleha_consensus PUBLIC saleha_common)

add_library(saleha_consensus_shared SHARED
    consensus/src/pbft.cpp
)
target_include_directories(saleha_consensus_shared PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/consensus/include
)
target_link_libraries(saleha_consensus_shared PUBLIC saleha_common)
set_target_properties(saleha_consensus_shared PROPERTIES OUTPUT_NAME "saleha_consensus")

# ─── Federated Learning Library ───
add_library(saleha_federated STATIC
    federated/src/federated_learning.cpp
)
target_include_directories(saleha_federated PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/federated/include
)
target_link_libraries(saleha_federated PUBLIC saleha_common)

# ─── Emergence Detector (GNN) Library (Static & Shared DLL) ───
add_library(saleha_gnn STATIC
    gnn/src/emergence_detector.cpp
)
target_include_directories(saleha_gnn PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/gnn/include
)
target_link_libraries(saleha_gnn PUBLIC saleha_common)

add_library(saleha_gnn_shared SHARED
    gnn/src/emergence_detector.cpp
)
target_include_directories(saleha_gnn_shared PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/gnn/include
)
target_link_libraries(saleha_gnn_shared PUBLIC saleha_common)
set_target_properties(saleha_gnn_shared PROPERTIES OUTPUT_NAME "saleha_gnn")


# ─── Ring Buffer Benchmark / Test Executable ───
add_executable(test_ring_buffer
    test_ring_buffer.cpp
)
target_link_libraries(test_ring_buffer PRIVATE saleha_common)
