# `saleha/core/security`

Silicon scanner, Merkle provenance trees, post-quantum crypto guards, and automated API fuzzers.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `agent_gateway.py`
Zero-Trust Agent Governance & Security Gateway (2026 Blueprint).

- **Classes**: `RiskLevel`, `ScopedOBOToken`, `HumanApprovalRequiredError`, `ZeroTrustGateway`

### `agent_permissions.py`
Saleha Core: Zero-Trust Capability-Based Agent Permissions (AgentShield)

- **Classes**: `FilesystemPolicy`, `NetworkPolicy`, `ProcessPolicy`, `AgentCapabilityToken`, `PolicyEnforcementEngine`

### `api_fuzzer.py`
Saleha Core: Autonomous Bug Bounty & API Fuzzing Agent

- **Classes**: `FuzzingFinding`, `FuzzingReport`, `APIFuzzer`

### `constitutional_guard.py`
Saleha Core: a four-pattern regex screen for a few dangerous literals.

- **Classes**: `ConstitutionalClauseViolation`, `ConstitutionalAuditReport`, `ConstitutionalGuard`

### `cyber_proof_agent.py`
Proof-carrying cyber defense: sandboxed exploit -> patch proof, counterfactual hunk reverts, mutation stress, static residual scan, antibody store + sibling sweep, and a hash-chained receipt ledger.

- **Classes**: `ProofConfig`, `CyberProofResult`
- **Key Functions**: `prove_vulnerability()`, `sweep_antibodies()`, `verify_receipt_chain()`

### `merkle_provenance.py`
Saleha Core: Merkle-Tree Cryptographic Audit Provenance Ledger (MerkleProvenanceLedger)

- **Classes**: `MerkleAuditLeaf`, `MerkleAuditProof`, `MerkleProvenanceLedger`

### `pqc_guard.py`
Saleha SHA3-Based Symmetric Vault Guard.

- **Classes**: `SymmetricKeyMaterial`, `SymmetricEncryptedPayload`, `Sha3VaultGuard`

### `red_team_engine.py`
Saleha Core: Autonomous Adversarial Red-Team Fuzzer & Exploit Generator (AgentShield)

- **Classes**: `RedTeamFinding`, `RedTeamAuditReport`, `RedTeamEngine`

### `rns_ntt.py`
Saleha Core: Montgomery Arithmetic + Negacyclic NTT Polynomial Multiply.

- **Classes**: `Montgomery`, `NTTPlan`

### `safety_patterns.py`
Saleha Core: Shared Safety Patterns

- **Classes**: `DangerPattern`, `BlockedConstruct`
- **Key Functions**: `get_blocked_import_list()`, `find_blocked_constructs()`, `check_dangerous()`, `check_all_dangerous()`

### `sec_ded.py`
Saleha Core: Hamming (72, 64) SEC-DED Error Correction.

- **Classes**: `SecDedResult`
- **Key Functions**: `encode()`, `decode()`

### `sentinel_rs.py`
Saleha Sentinel-RS 2.0: Bare-Metal High-Performance Network & Cyber Guardian.

- **Classes**: `ScanResult`, `SentinelRSScanner`

### `silicon_scanner.py`
Saleha Core: SiliconCopilot Hardware & RTL Security Scanner

- **Classes**: `SiliconVulnerability`, `SiliconScanner`

### `spics_fuzz_engine.py`
Saleha Core: SPICS (Self-Play Invariant Code Synthesis) & Property Fuzzing Engine

- **Classes**: `FuzzPropertyResult`, `SPICSFuzzEngine`

### `threat_modeler.py`
Saleha Core: STRIDE threat checklist, verified against the codebase.

- **Classes**: `ThreatFinding`, `ThreatModelReport`, `ThreatModeler`

### `untrusted_content.py`
Saleha Core: Untrusted Content Guard

- **Classes**: `ContentScan`
- **Key Functions**: `scan()`, `neutralise_tool_fences()`, `wrap()`, `wrap_and_scan()`

### `vault.py`
Saleha Core: Encrypted Secret & Knowledge Vault

- **Classes**: `SecretMetadata`, `EncryptedVault`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.security` and registered in the centralized lazy loader `saleha/core/__init__.py`.
