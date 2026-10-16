# Saleha AI -- Domain Agent Profiles Catalog

Saleha parses and adopts the domain personas defined in `saleha/skills/agent_*.md` (list them for the current set).

---

## Catalog of Specialized Agent Profiles

| Profile ID | Role Name | Primary Responsibilities & Expertise |
|---|---|---|
| `agent_sde` | Core Distributed Systems SDE | Low-latency algorithms, concurrency, state machines, clean code. |
| `agent_software_designer` | Software Designer & LLD Architect | Domain-Driven Design (DDD), interface contracts, schema design. |
| `agent_security_engineer` | Application & Cloud Security Engineer | Vulnerability scanning, SAST audits, auth & cryptography. |
| `agent_product_manager` | Principal Product Manager | PRD drafting, user stories, acceptance criteria, scope definition. |
| `agent_test_automation_engineer`| Senior Test Automation Architect | Automated `unittest` / `pytest` suites, edge case verification. |
| `agent_cloud_architect` | Principal Cloud Solutions Architect | Scalable cloud topology, microservices, Docker/K8s containerization. |
| `agent_data_engineer` | Senior Data & Pipeline Engineer | ETL/ELT pipelines, streaming, database schemas, Spark. |
| `agent_devops_engineer` | Lead DevOps & GitOps Engineer | CI/CD automation, GitHub Actions, infrastructure as code. |
| `agent_ai_engineer` | Principal GenAI & Agent Systems Engineer | Prompt engineering, multi-agent orchestration, RAG embeddings. |
| `agent_sre` | Principal Site Reliability Engineer | Observability, SLO/SLA management, resilience & fault-tolerance. |
| `agent_ui_ux_designer` | Principal Design Systems Architect | Accessible UI layouts, component libraries, responsive design. |
| `agent_business_analyst` | Senior Business Systems Analyst | Functional specifications, KPI modeling, business rules. |
| `agent_project_manager` | Technical Project Manager | Milestone tracking, risk mitigation, delivery estimation. |
| `agent_scrum_master` | Agile Coach & Scrum Master | Sprint planning, team alignment, retrospective coaching. |
| `agent_performance_tester` | Performance & Stress Testing Engineer | Load testing, bottleneck profiling, memory leak detection. |
| `agent_compliance_officer` | Chief Compliance & Privacy Officer | GDPR/HIPAA audits, license compliance, data retention. |
| `agent_hardware_engineer` | Principal Hardware Systems Engineer | Embedded firmware, microcontroller architectures, I/O protocols. |
| `agent_pcb_designer` | Senior PCB Layout Specialist | Signal integrity, board schematics, component placement. |
| `agent_programmer` | Core Programmer & Code Synthesizer | Fast script generation, algorithmic implementations. |
| `agent_software_engineer` | Senior Software Engineer | Generalist software engineering across full-stack applications. |
| `agent_cloud_resilience` | Lead Cloud Resilience & SRE Architect | Failure-domain design, chaos testing, multi-region resilience. |
| `agent_embedded_firmware` | Principal Embedded Systems & RTOS Firmware Architect | RTOS scheduling, bare-metal drivers, real-time constraints. |
| `agent_finops_token_economist` | Lead FinOps & Token Economics Optimization Architect | Inference cost modeling, token budgeting, spend attribution. |
| `agent_neuro_optimizer` | Principal Neural Compiler & Tensor Optimizer | Kernel fusion, quantization, tensor graph optimization. |
| `agent_p2p_swarm_coordinator` | P2P Mesh Swarm Coordinator & Consensus Arbiter | Peer coordination, consensus arbitration, swarm scheduling. |
| `agent_quantum_symbolic` | Formal Verification & Symbolic Logic Architect | SMT/Z3 proofs, invariants, symbolic constraint solving. |
| `agent_semantic_data_pipeline` | Principal Real-Time Streaming & Vector Lakehouse Architect | Streaming ingestion, vector stores, semantic indexing. |
| `agent_silicon_architect` | Principal Silicon & Hardware RTL Architect | RTL design, Verilog synthesis, hardware datapaths. |
| `agent_spatial_3d_engine` | Principal 3D Graphics & Spatial WebGPU Engineer | WebGPU pipelines, spatial math, real-time rendering. |
| `agent_zero_day_hunter` | Autonomous Exploit Defense & Fuzzing Red-Teamer | Fuzzing campaigns, exploit discovery, red-team defense. |
| `agent_simple_chat` | Simple Chat & Everyday Assistant | Everyday chat, greetings, questions, explanations in user's language. |

---

## Adopting Agent Personas

### In CLI:

```powershell
# Adopt specific persona for a task
saleha run "Implement distributed Raft consensus node" -p sde
saleha run "Audit JWT auth handler" -p security_engineer
```

### In VS Code Studio:

Select the persona from the dropdown menu in the Saleha Sidebar Studio.
