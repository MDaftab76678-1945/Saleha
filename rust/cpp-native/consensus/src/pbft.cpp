#include "../include/pbft.hpp"
#include <unordered_map>
#include <queue>
#if __has_include(<openssl/sha.h>)
#include <openssl/sha.h>
#define SALEHA_HAS_OPENSSL 1
#endif

#ifndef SALEHA_HAS_OPENSSL
namespace {
inline uint32_t rotr(uint32_t x, uint32_t n) { return (x >> n) | (x << (32 - n)); }
inline uint32_t ch(uint32_t x, uint32_t y, uint32_t z) { return (x & y) ^ (~x & z); }
inline uint32_t maj(uint32_t x, uint32_t y, uint32_t z) { return (x & y) ^ (x & z) ^ (y & z); }
inline uint32_t sig0(uint32_t x) { return rotr(x, 2) ^ rotr(x, 13) ^ rotr(x, 22); }
inline uint32_t sig1(uint32_t x) { return rotr(x, 6) ^ rotr(x, 11) ^ rotr(x, 25); }
inline uint32_t theta0(uint32_t x) { return rotr(x, 7) ^ rotr(x, 18) ^ (x >> 3); }
inline uint32_t theta1(uint32_t x) { return rotr(x, 17) ^ rotr(x, 19) ^ (x >> 10); }

static const uint32_t K256[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
};

std::string portable_sha256(const std::string& input) {
    uint32_t h[8] = {
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
        0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19
    };
    std::vector<uint8_t> msg(input.begin(), input.end());
    uint64_t bit_len = msg.size() * 8;
    msg.push_back(0x80);
    while ((msg.size() % 64) != 56) {
        msg.push_back(0x00);
    }
    for (int i = 7; i >= 0; --i) {
        msg.push_back(static_cast<uint8_t>((bit_len >> (i * 8)) & 0xff));
    }
    for (size_t chunk = 0; chunk < msg.size(); chunk += 64) {
        uint32_t w[64];
        for (int i = 0; i < 16; ++i) {
            w[i] = (static_cast<uint32_t>(msg[chunk + i * 4]) << 24)
                 | (static_cast<uint32_t>(msg[chunk + i * 4 + 1]) << 16)
                 | (static_cast<uint32_t>(msg[chunk + i * 4 + 2]) << 8)
                 | (static_cast<uint32_t>(msg[chunk + i * 4 + 3]));
        }
        for (int i = 16; i < 64; ++i) {
            w[i] = theta1(w[i - 2]) + w[i - 7] + theta0(w[i - 15]) + w[i - 16];
        }
        uint32_t a = h[0], b = h[1], c = h[2], d = h[3];
        uint32_t e = h[4], f = h[5], g = h[6], h_val = h[7];
        for (int i = 0; i < 64; ++i) {
            uint32_t t1 = h_val + sig1(e) + ch(e, f, g) + K256[i] + w[i];
            uint32_t t2 = sig0(a) + maj(a, b, c);
            h_val = g;
            g = f;
            f = e;
            e = d + t1;
            d = c;
            c = b;
            b = a;
            a = t1 + t2;
        }
        h[0] += a; h[1] += b; h[2] += c; h[3] += d;
        h[4] += e; h[5] += f; h[6] += g; h[7] += h_val;
    }
    char buf[65];
    snprintf(buf, sizeof(buf),
             "%08x%08x%08x%08x%08x%08x%08x%08x",
             h[0], h[1], h[2], h[3], h[4], h[5], h[6], h[7]);
    return std::string(buf);
}
} // namespace
#endif

namespace saleha::consensus {

struct PBFTNode::Impl {
    uint32_t node_id;
    PBFTConfig config;
    uint64_t view_number = 0;
    uint64_t sequence_number = 0;
    
    std::unordered_map<uint64_t, PBFTMessage> pre_prepare_log;
    std::unordered_map<uint64_t, std::unordered_map<uint32_t, PBFTMessage>> prepare_log;
    std::unordered_map<uint64_t, std::unordered_map<uint32_t, PBFTMessage>> commit_log;
    
    std::queue<Request> request_queue;
    std::vector<Request> committed_requests;
    
    MessageSender message_sender;
    RequestExecutor request_executor;
    
    bool is_executing = false;
    
    explicit Impl(uint32_t id, PBFTConfig cfg)
        : node_id(id), config(cfg) {}
    
    uint32_t get_primary() const {
        return view_number % config.total_nodes;
    }
    
    void send_message(const PBFTMessage& msg, uint32_t target) {
        if (message_sender) {
            message_sender(msg, target);
        }
    }
    
    void broadcast_message(const PBFTMessage& msg) {
        for (uint32_t i = 0; i < config.total_nodes; ++i) {
            if (i != node_id) {
                send_message(msg, i);
            }
        }
    }
    
    std::string execute_request(const Request& request) {
        if (request_executor) {
            return request_executor(request);
        }
        return "OK";
    }
    
    bool has_quorum(const std::unordered_map<uint32_t, PBFTMessage>& messages) const {
        return messages.size() >= (2 * config.max_faulty + 1);
    }
};

PBFTNode::PBFTNode(uint32_t node_id, PBFTConfig config)
    : pimpl_(std::make_unique<Impl>(node_id, config)) {}

PBFTNode::~PBFTNode() = default;

std::expected<void, std::string> PBFTNode::receive_request(const Request& request) {
    if (!is_primary()) {
        return std::unexpected("Not primary node");
    }
    
    uint64_t seq_num = ++pimpl_->sequence_number;
    
    PBFTMessage pre_prepare;
    pre_prepare.type = MessageType::PRE_PREPARE;
    pre_prepare.view_number = pimpl_->view_number;
    pre_prepare.sequence_number = seq_num;
    pre_prepare.request_digest = request.compute_digest();
    pre_prepare.sender_id = pimpl_->node_id;
    pre_prepare.timestamp = now();
    
    pimpl_->pre_prepare_log[seq_num] = pre_prepare;
    pimpl_->broadcast_message(pre_prepare);
    
    return {};
}

std::expected<void, std::string> PBFTNode::receive_message(const PBFTMessage& message) {
    if (!message.verify_signature()) {
        return std::unexpected("Invalid signature");
    }
    
    if (message.view_number != pimpl_->view_number) {
        return std::unexpected("View number mismatch");
    }
    
    switch (message.type) {
        case MessageType::PRE_PREPARE: {
            if (message.sender_id != pimpl_->get_primary()) {
                return std::unexpected("PRE-PREPARE not from primary");
            }
            
            pimpl_->pre_prepare_log[message.sequence_number] = message;
            
            PBFTMessage prepare;
            prepare.type = MessageType::PREPARE;
            prepare.view_number = pimpl_->view_number;
            prepare.sequence_number = message.sequence_number;
            prepare.request_digest = message.request_digest;
            prepare.sender_id = pimpl_->node_id;
            
            pimpl_->prepare_log[message.sequence_number][pimpl_->node_id] = prepare;
            pimpl_->broadcast_message(prepare);
            break;
        }
        
        case MessageType::PREPARE: {
            pimpl_->prepare_log[message.sequence_number][message.sender_id] = message;
            
            if (pimpl_->has_quorum(pimpl_->prepare_log[message.sequence_number])) {
                PBFTMessage commit;
                commit.type = MessageType::COMMIT;
                commit.view_number = pimpl_->view_number;
                commit.sequence_number = message.sequence_number;
                commit.request_digest = message.request_digest;
                commit.sender_id = pimpl_->node_id;
                
                pimpl_->commit_log[message.sequence_number][pimpl_->node_id] = commit;
                pimpl_->broadcast_message(commit);
            }
            break;
        }
        
        case MessageType::COMMIT: {
            pimpl_->commit_log[message.sequence_number][message.sender_id] = message;
            
            if (pimpl_->has_quorum(pimpl_->commit_log[message.sequence_number])) {
                Request request;
                request.operation = "EXECUTE";
                request.data = message.request_digest;
                
                std::string result = pimpl_->execute_request(request);
                pimpl_->committed_requests.push_back(request);
            }
            break;
        }
        
        default:
            break;
    }
    
    return {};
}

std::vector<Request> PBFTNode::get_committed_requests() const {
    return pimpl_->committed_requests;
}

uint64_t PBFTNode::get_view_number() const noexcept {
    return pimpl_->view_number;
}

uint32_t PBFTNode::get_node_id() const noexcept {
    return pimpl_->node_id;
}

bool PBFTNode::is_primary() const noexcept {
    return pimpl_->node_id == pimpl_->get_primary();
}

std::expected<void, std::string> PBFTNode::initiate_view_change() {
    pimpl_->view_number++;
    
    PBFTMessage view_change;
    view_change.type = MessageType::VIEW_CHANGE;
    view_change.view_number = pimpl_->view_number;
    view_change.sender_id = pimpl_->node_id;
    
    pimpl_->broadcast_message(view_change);
    
    return {};
}

void PBFTNode::set_message_sender(MessageSender sender) {
    pimpl_->message_sender = std::move(sender);
}

void PBFTNode::set_request_executor(RequestExecutor executor) {
    pimpl_->request_executor = std::move(executor);
}

std::string Request::compute_digest() const {
    std::string payload_str = std::to_string(client_id) + operation + this->data + std::to_string(timestamp);
#ifdef SALEHA_HAS_OPENSSL
    unsigned char hash[SHA256_DIGEST_LENGTH];
    SHA256(reinterpret_cast<const unsigned char*>(payload_str.c_str()), payload_str.size(), hash);
    std::string digest;
    char buffer[3];
    for (int i = 0; i < SHA256_DIGEST_LENGTH; ++i) {
        snprintf(buffer, sizeof(buffer), "%02x", hash[i]);
        digest += buffer;
    }
    return digest;
#else
    return portable_sha256(payload_str);
#endif
}

bool PBFTMessage::verify_signature() const {
    return !signature.empty();
}

PBFTNetwork::PBFTNetwork(size_t num_nodes, size_t num_byzantine) {
    PBFTConfig config;
    config.total_nodes = num_nodes;
    config.max_faulty = num_byzantine;
    
    for (size_t i = 0; i < num_nodes; ++i) {
        auto node = std::make_unique<PBFTNode>(static_cast<uint32_t>(i), config);
        
        node->set_message_sender([this](const PBFTMessage& msg, [[maybe_unused]] uint32_t target) {
            message_queue_.push_back(msg);
        });
        
        node->set_request_executor([](const Request& req) {
            return "EXECUTED: " + req.data;
        });
        
        nodes_.push_back(std::move(node));
    }
}

std::expected<std::string, std::string> PBFTNetwork::submit_request(const Request& request) {
    uint32_t primary = 0;
    auto res = nodes_[primary]->receive_request(request);
    if (!res) {
        return std::unexpected(res.error());
    }
    return request.compute_digest();
}

std::string PBFTNetwork::get_state() const {
    std::string state = "Network State:\n";
    for (const auto& node : nodes_) {
        state += "Node " + std::to_string(node->get_node_id()) + 
                 " - View: " + std::to_string(node->get_view_number()) +
                 " - Committed: " + std::to_string(node->get_committed_requests().size()) + "\n";
    }
    return state;
}

void PBFTNetwork::process_messages() {
    while (!message_queue_.empty()) {
        PBFTMessage msg = message_queue_.front();
        message_queue_.erase(message_queue_.begin());
        
        for (auto& node : nodes_) {
            if (node->get_node_id() != msg.sender_id) {
                [[maybe_unused]] auto res = node->receive_message(msg);
            }
        }
    }
}

} // namespace saleha::consensus

// ═══════════════════════════════════════════════
// C-ABI Export Interface for PBFT Consensus FFI
// ═══════════════════════════════════════════════

#ifdef _WIN32
  #define PBFT_API extern "C" __declspec(dllexport)
#else
  #define PBFT_API extern "C" __attribute__((visibility("default")))
#endif

PBFT_API void* pbft_network_create(size_t num_nodes, size_t num_byzantine) {
    try {
        return new saleha::consensus::PBFTNetwork(num_nodes, num_byzantine);
    } catch (...) {
        return nullptr;
    }
}

PBFT_API void pbft_network_destroy(void* handle) {
    if (handle) {
        delete static_cast<saleha::consensus::PBFTNetwork*>(handle);
    }
}

PBFT_API int32_t pbft_network_submit(
    void* handle,
    uint64_t client_id,
    const char* operation,
    const char* data,
    char* out_digest,
    size_t digest_max_len
) {
    if (!handle || !operation || !data || !out_digest) return -1;
    auto* net = static_cast<saleha::consensus::PBFTNetwork*>(handle);
    saleha::consensus::Request req{
        .client_id = client_id,
        .operation = operation,
        .data = data,
        .timestamp = static_cast<uint64_t>(std::chrono::system_clock::now().time_since_epoch().count()),
        .signature = {0x01, 0x02, 0x03},
    };
    auto res = net->submit_request(req);
    if (!res) return -2;
    std::string digest = *res;
    snprintf(out_digest, digest_max_len, "%s", digest.c_str());
    return 0;
}

PBFT_API void pbft_network_process_messages(void* handle) {
    if (handle) {
        static_cast<saleha::consensus::PBFTNetwork*>(handle)->process_messages();
    }
}

PBFT_API int32_t pbft_quorum_validate(size_t approve_votes, size_t total_nodes, size_t max_faulty) {
    size_t f = (max_faulty > 0) ? max_faulty : (total_nodes - 1) / 3;
    size_t required = 2 * f + 1;
    return (approve_votes >= required) ? 1 : 0;
}

