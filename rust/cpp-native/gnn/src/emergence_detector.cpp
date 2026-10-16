#include "../include/emergence_detector.hpp"
#include "../../common/include/common.hpp"
#include <algorithm>
#include <cmath>
#include <random>
#include <unordered_set>

namespace saleha::gnn {

void Graph::add_node(uint32_t id, size_t feature_dim) {
    nodes[id] = Node(id, feature_dim);
}

void Graph::add_edge(uint32_t source, uint32_t target, float weight) {
    edges.push_back({source, target, weight, {}});
}

std::vector<uint32_t> Graph::get_neighbors(uint32_t node_id) const {
    std::vector<uint32_t> neighbors;
    for (const auto& edge : edges) {
        if (edge.source == node_id) {
            neighbors.push_back(edge.target);
        } else if (edge.target == node_id) {
            neighbors.push_back(edge.source);
        }
    }
    // Sorted so a node's neighbour order -- and therefore the order floats are
    // accumulated in -- is the same on every run.
    std::sort(neighbors.begin(), neighbors.end());
    return neighbors;
}

std::vector<uint32_t> Graph::sorted_node_ids() const {
    // Graph::nodes is a std::unordered_map, and its iteration order is not
    // specified. Every detector that walked it directly produced
    // run-dependent results: the same healthy 4-agent swarm was classified as
    // CASCADE_FAILURE on some runs and clean on others, which surfaced as a
    // test that passed 38 times out of 60 and failed the rest. Every detector
    // below iterates through this instead.
    std::vector<uint32_t> ids;
    ids.reserve(nodes.size());
    for (const auto& entry : nodes) {
        ids.push_back(entry.first);
    }
    std::sort(ids.begin(), ids.end());
    return ids;
}

GraphSAGELayer::GraphSAGELayer(size_t input_dim, size_t output_dim)
    : input_dim_(input_dim), output_dim_(output_dim) {
    initialize_weights();
}

void GraphSAGELayer::initialize_weights() {
    std::mt19937 rng(42);
    std::normal_distribution<float> dist(0.0f, 0.1f);
    
    weight_self_.resize(input_dim_, std::vector<float>(output_dim_));
    weight_neighbor_.resize(input_dim_, std::vector<float>(output_dim_));
    
    for (size_t i = 0; i < input_dim_; ++i) {
        for (size_t j = 0; j < output_dim_; ++j) {
            weight_self_[i][j] = dist(rng);
            weight_neighbor_[i][j] = dist(rng);
        }
    }
}

std::vector<float> GraphSAGELayer::aggregate_neighbors(
    const Graph& graph,
    uint32_t node_id
) const {
    auto neighbors = graph.get_neighbors(node_id);
    
    if (neighbors.empty()) {
        return std::vector<float>(input_dim_, 0.0f);
    }
    
    std::vector<float> aggregated(input_dim_, 0.0f);
    for (uint32_t neighbor_id : neighbors) {
        const auto& neighbor = graph.nodes.at(neighbor_id);
        for (size_t i = 0; i < input_dim_; ++i) {
            aggregated[i] += neighbor.features[i];
        }
    }
    
    for (auto& val : aggregated) {
        val /= neighbors.size();
    }
    
    return aggregated;
}

std::vector<float> GraphSAGELayer::relu(const std::vector<float>& x) const {
    std::vector<float> result(x.size());
    for (size_t i = 0; i < x.size(); ++i) {
        result[i] = std::max(0.0f, x[i]);
    }
    return result;
}

void GraphSAGELayer::forward(Graph& graph) {
    for (uint32_t node_id : graph.sorted_node_ids()) {
        Node& node = graph.nodes.at(node_id);
        auto neighbor_agg = aggregate_neighbors(graph, node_id);
        
        std::vector<float> combined(input_dim_);
        for (size_t i = 0; i < input_dim_; ++i) {
            combined[i] = node.features[i] + neighbor_agg[i];
        }
        
        std::vector<float> output(output_dim_, 0.0f);
        for (size_t i = 0; i < input_dim_; ++i) {
            for (size_t j = 0; j < output_dim_; ++j) {
                output[j] += combined[i] * (weight_self_[i][j] + weight_neighbor_[i][j]);
            }
        }
        
        node.embedding = relu(output);
    }
}

std::vector<float> GraphSAGELayer::get_embedding(uint32_t node_id) const {
    return {};
}

struct EmergenceDetector::Impl {
    Config config;
    std::vector<GraphSAGELayer> gnn_layers;
    
    explicit Impl(Config cfg) : config(cfg) {
        size_t dim = cfg.embedding_dim;
        gnn_layers.emplace_back(dim, dim);
        gnn_layers.emplace_back(dim, dim);
    }
};

EmergenceDetector::EmergenceDetector()
    : EmergenceDetector(Config{}) {}

EmergenceDetector::EmergenceDetector(Config config)
    : pimpl_(std::make_unique<Impl>(config)) {}

EmergenceDetector::~EmergenceDetector() = default;

float EmergenceDetector::compute_embedding_similarity(
    const std::vector<float>& a,
    const std::vector<float>& b
) const {
    return cosine_similarity(a, b);
}

std::vector<EmergencePattern> EmergenceDetector::analyze(const Graph& graph) {
    std::vector<EmergencePattern> patterns;
    
    Graph mutable_graph = graph;
    for (auto& layer : pimpl_->gnn_layers) {
        layer.forward(mutable_graph);
    }
    
    auto consensus = detect_consensus_clusters(mutable_graph);
    for (const auto& cluster : consensus) {
        if (cluster.size() >= pimpl_->config.min_cluster_size) {
            EmergencePattern pattern;
            pattern.type = EmergencePattern::Type::CONSENSUS_CLUSTER;
            pattern.involved_agents = cluster;
            pattern.confidence = 0.9f;
            pattern.description = "Consensus cluster detected";
            pattern.timestamp = 0;
            patterns.push_back(pattern);
        }
    }
    
    auto divergence = detect_divergence(mutable_graph);
    patterns.insert(patterns.end(), divergence.begin(), divergence.end());
    
    auto cascades = detect_cascade_failures(mutable_graph);
    patterns.insert(patterns.end(), cascades.begin(), cascades.end());
    
    auto collective = detect_collective_intelligence(mutable_graph);
    patterns.insert(patterns.end(), collective.begin(), collective.end());
    
    return patterns;
}

std::vector<std::vector<uint32_t>> EmergenceDetector::detect_consensus_clusters(
    const Graph& graph
) {
    std::vector<std::vector<uint32_t>> clusters;
    std::unordered_set<uint32_t> visited;
    
    for (uint32_t node_id : graph.sorted_node_ids()) {
        const Node& node = graph.nodes.at(node_id);
        if (visited.count(node_id)) continue;
        
        std::vector<uint32_t> cluster = {node_id};
        visited.insert(node_id);
        
        for (uint32_t other_id : graph.sorted_node_ids()) {
            if (visited.count(other_id)) continue;
            const Node& other_node = graph.nodes.at(other_id);
            
            float similarity = compute_embedding_similarity(node.embedding, other_node.embedding);
            if (similarity > pimpl_->config.consensus_threshold) {
                cluster.push_back(other_id);
                visited.insert(other_id);
            }
        }
        
        if (cluster.size() >= pimpl_->config.min_cluster_size) {
            clusters.push_back(cluster);
        }
    }
    
    return clusters;
}

std::vector<EmergencePattern> EmergenceDetector::detect_divergence(const Graph& graph) {
    std::vector<EmergencePattern> patterns;
    
    std::vector<float> mean_embedding(pimpl_->config.embedding_dim, 0.0f);
    for (uint32_t node_id : graph.sorted_node_ids()) {
        const Node& node = graph.nodes.at(node_id);
        for (size_t i = 0; i < pimpl_->config.embedding_dim; ++i) {
            mean_embedding[i] += node.embedding[i];
        }
    }
    for (auto& val : mean_embedding) {
        val /= graph.nodes.size();
    }
    
    std::vector<float> std_dev(pimpl_->config.embedding_dim, 0.0f);
    for (uint32_t node_id : graph.sorted_node_ids()) {
        const Node& node = graph.nodes.at(node_id);
        for (size_t i = 0; i < pimpl_->config.embedding_dim; ++i) {
            float diff = node.embedding[i] - mean_embedding[i];
            std_dev[i] += diff * diff;
        }
    }
    for (auto& val : std_dev) {
        val = std::sqrt(val / graph.nodes.size());
    }
    
    std::vector<uint32_t> outliers;
    for (uint32_t node_id : graph.sorted_node_ids()) {
        const Node& node = graph.nodes.at(node_id);
        float z_score_sum = 0.0f;
        for (size_t i = 0; i < pimpl_->config.embedding_dim; ++i) {
            float z = std::abs(node.embedding[i] - mean_embedding[i]) / (std_dev[i] + 1e-8f);
            z_score_sum += z;
        }
        
        float avg_z = z_score_sum / pimpl_->config.embedding_dim;
        if (avg_z > pimpl_->config.anomaly_threshold) {
            outliers.push_back(node_id);
        }
    }
    
    if (outliers.size() > 0) {
        EmergencePattern pattern;
        pattern.type = EmergencePattern::Type::BEHAVIORAL_DIVERGENCE;
        pattern.involved_agents = outliers;
        pattern.confidence = 0.85f;
        pattern.description = "Behavioral divergence detected";
        pattern.timestamp = 0;
        patterns.push_back(pattern);
    }
    
    return patterns;
}

std::vector<EmergencePattern> EmergenceDetector::detect_cascade_failures(const Graph& graph) {
    std::vector<EmergencePattern> patterns;

    // Iterate node ids in ascending order. Graph::nodes is a
    // std::unordered_map, whose iteration order is not specified and in
    // practice changes between runs, which made this detector return
    // different patterns for identical input -- the same healthy swarm was
    // reported as CASCADE_FAILURE on some runs and clean on others.
    std::vector<uint32_t> node_ids;
    node_ids.reserve(graph.nodes.size());
    for (const auto& entry : graph.nodes) {
        node_ids.push_back(entry.first);
    }
    std::sort(node_ids.begin(), node_ids.end());

    for (uint32_t node_id : node_ids) {
        const Node& node = graph.nodes.at(node_id);
        auto neighbors = graph.get_neighbors(node_id);
        std::sort(neighbors.begin(), neighbors.end());

        size_t failing_neighbors = 0;
        for (uint32_t neighbor_id : neighbors) {
            const auto& neighbor = graph.nodes.at(neighbor_id);
            float norm_val = 0.0f;
            for (float val : neighbor.embedding) {
                norm_val += val * val;
            }
            if (std::sqrt(norm_val) < 0.1f) {
                failing_neighbors++;
            }
        }

        // Strict majority, computed without integer division. The previous
        // `neighbors.size() / 2` rounds down, so a node whose neighbours all
        // fail was never reported when it had an even number of them.
        if (neighbors.empty()) {
            continue;
        }
        if (failing_neighbors * 2 > neighbors.size()) {
            EmergencePattern pattern;
            pattern.type = EmergencePattern::Type::CASCADE_FAILURE;
            pattern.involved_agents = {node_id};
            pattern.confidence = 0.9f;
            pattern.description = "Cascade failure detected";
            pattern.timestamp = 0;
            patterns.push_back(pattern);
        }
    }
    
    return patterns;
}

std::vector<EmergencePattern> EmergenceDetector::detect_collective_intelligence(const Graph& graph) {
    std::vector<EmergencePattern> patterns;
    
    size_t similar_pairs = 0;
    size_t total_pairs = 0;
    
    std::vector<std::pair<uint32_t, Node>> node_list(graph.nodes.begin(), graph.nodes.end());
    
    for (size_t i = 0; i < node_list.size(); ++i) {
        for (size_t j = i + 1; j < node_list.size(); ++j) {
            float similarity = compute_embedding_similarity(
                node_list[i].second.embedding,
                node_list[j].second.embedding
            );
            
            if (similarity > 0.7f) {
                similar_pairs++;
            }
            total_pairs++;
        }
    }
    
    float collective_ratio = static_cast<float>(similar_pairs) / total_pairs;
    
    if (collective_ratio > 0.8f) {
        EmergencePattern pattern;
        pattern.type = EmergencePattern::Type::COLLECTIVE_INTELLIGENCE;
        for (uint32_t node_id : graph.sorted_node_ids()) {
            pattern.involved_agents.push_back(node_id);
        }
        pattern.confidence = collective_ratio;
        pattern.description = "Collective intelligence detected";
        pattern.timestamp = 0;
        patterns.push_back(pattern);
    }
    
    return patterns;
}

} // namespace saleha::gnn

// ═══════════════════════════════════════════════
// C-ABI Export Interface for GNN Emergence FFI
// ═══════════════════════════════════════════════

#ifdef _WIN32
  #define GNN_API extern "C" __declspec(dllexport)
#else
  #define GNN_API extern "C" __attribute__((visibility("default")))
#endif

GNN_API void* gnn_graph_create() {
    return new (std::nothrow) saleha::gnn::Graph();
}

GNN_API void gnn_graph_destroy(void* handle) {
    if (handle) {
        delete static_cast<saleha::gnn::Graph*>(handle);
    }
}

GNN_API int32_t gnn_graph_add_node(void* handle, uint32_t node_id, const float* features, size_t feature_dim) {
    if (!handle) return -1;
    auto* g = static_cast<saleha::gnn::Graph*>(handle);
    g->add_node(node_id, feature_dim);
    if (features && feature_dim > 0) {
        g->nodes[node_id].features.assign(features, features + feature_dim);
    }
    return 0;
}

GNN_API int32_t gnn_graph_add_edge(void* handle, uint32_t source, uint32_t target, float weight) {
    if (!handle) return -1;
    auto* g = static_cast<saleha::gnn::Graph*>(handle);
    g->add_edge(source, target, weight);
    return 0;
}

GNN_API void* gnn_detector_create(size_t embedding_dim, size_t num_layers) {
    saleha::gnn::EmergenceDetector::Config cfg;
    cfg.embedding_dim = embedding_dim > 0 ? embedding_dim : 64;
    cfg.num_gnn_layers = num_layers > 0 ? num_layers : 2;
    return new (std::nothrow) saleha::gnn::EmergenceDetector(cfg);
}

GNN_API void gnn_detector_destroy(void* handle) {
    if (handle) {
        delete static_cast<saleha::gnn::EmergenceDetector*>(handle);
    }
}

GNN_API int32_t gnn_detector_analyze(
    void* detector_handle,
    void* graph_handle,
    int32_t* out_types,
    float* out_confidences,
    size_t max_patterns,
    size_t* out_count
) {
    if (!detector_handle || !graph_handle || !out_count) return -1;
    auto* det = static_cast<saleha::gnn::EmergenceDetector*>(detector_handle);
    auto* g = static_cast<saleha::gnn::Graph*>(graph_handle);
    
    auto patterns = det->analyze(*g);
    size_t count = std::min(patterns.size(), max_patterns);
    for (size_t i = 0; i < count; ++i) {
        if (out_types) out_types[i] = static_cast<int32_t>(patterns[i].type);
        if (out_confidences) out_confidences[i] = patterns[i].confidence;
    }
    *out_count = patterns.size();
    return 0;
}

GNN_API float gnn_compute_gini(const float* volumes, size_t count) {
    if (!volumes || count < 2) return 0.0f;
    std::vector<float> sorted(volumes, volumes + count);
    std::sort(sorted.begin(), sorted.end());
    
    float total = 0.0f;
    for (float v : sorted) total += v;
    if (total <= 0.0f) return 0.0f;
    
    float diff_sum = 0.0f;
    for (size_t i = 0; i < count; ++i) {
        for (size_t j = 0; j < count; ++j) {
            diff_sum += std::abs(sorted[i] - sorted[j]);
        }
    }
    return diff_sum / (2.0f * count * total);
}

