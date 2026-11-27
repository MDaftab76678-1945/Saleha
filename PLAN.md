# PLAN.md -- the product direction

Source: the owner's stated goals (2026-10). This file is the contract for
what gets built next. Every phase names the proof that closes it -- a phase
is done when the proof exists, not when the code is written. Update this
file when direction changes; never mark something done without running the
proof.

## Where we are

- CLI, TUI and REST/SSE server ship from one core; local models via Ollama.
- MCP is wired (REA integrated and proven end-to-end); `saleha clone` runs
  evidence -> spec -> gap diff -> build with honest stage reporting.
- The benchmark harness is honest (refusals, held-out hard suite,
  provenance-gated leaderboard -- EVALS.md).
- Apps exist: desktop (Tauri, bundled Python), web, marketplace (Next.js,
  Prisma, Stripe + x402, Docker sandbox), landing (Astro).

## P1 -- Saleha Cloud client (hybrid: local + cloud in one product)

Goal: one Saleha, two modes. Saleha Cloud (subscription) and local (own
Ollama model). Local stays the default; cloud is always explicit.

- [x] `saleha-cloud:` provider: reads `SALEHA_API_KEY` + `SALEHA_CLOUD_URL`;
  honest error when unset; `SALEHA_LOCAL_ONLY=1` refuses it like every
  other cloud call. (Landed: SalehaCloudProvider, wire contract
  POST /v1/generate documented in its docstring. The "call works with a
  key" half is now proven live against the P2 server: real key, real
  HTTP, real local model, tokens returned; wrong/revoked key 401,
  over-quota 402.)
- [x] Every command's `-m` flag accepts local and cloud model names the
  same way -- both generate() and stream_generate() now route
  `saleha-cloud:` / `claude-code:` / `gemini:` prefixes straight to their
  provider (stream used to drop them into Ollama's "model not found").
- [x] Before a cloud call: show the estimated cost/latency and require
  explicit confirmation. Never a silent local->cloud fallback. (Implemented via
  `estimate_cloud_call`, `confirm_cloud_call`, and
  `FallbackChainProvider._gate_cloud_call` across `generate` and
  `stream_generate`, preserving non-silent cloud routing.)

Proof: with a key a cloud call works; without a key it fails with the real
reason; `SALEHA_LOCAL_ONLY=1` refuses it; no command falls back silently.

## P2 -- Saleha Cloud server (the subscription backend)

Goal: Saleha's own servers run the models; paying keys get them.

- [x] Auth + API-key issue/verify on the existing REST/SSE server; per-key
  rate and cost caps. (Landed: saleha/server/cloud_api.py -- sha256-hashed
  sk-saleha- keys, plaintext shown once, per-key calls/day + tokens/day
  quotas from a usage ledger; POST /v1/generate wired into the web server;
  `saleha cloud key-issue/key-list/key-revoke/usage` CLI. cost caps are
  token caps by design: billing is a subscription, and a fabricated
  per-token dollar price would be dishonest.)
- [x] Model pool on Saleha hardware (Ollama/vLLM); requests route only to
  valid keys; usage ledger per key. (The pool is this machine's Ollama for
  now, allowlisted via SALEHA_CLOUD_MODELS; vLLM comes with real Saleha
  hardware. Ledger rows carry key hash, model, tokens, UTC day.)
- [x] Billing hookup with the marketplace (Stripe + x402 already scaffolded
  there; the missing piece is key issuance after payment). (Landed:
  apps/marketplace/src/lib/cloud-keys.ts issues sk-saleha- keys and stores
  hashes into ~/.saleha/cloud_keys.json or via POST /v1/cloud/keys/issue;
  completePurchase() in purchases.ts issues subscription keys on payment;
  x402 subscription route at /api/v1/cloud/subscription settles payment
  and returns issued key; 5 tests in test_marketplace_billing_hookup.py
  prove wire execution, 401/402 refusals, and queryable usage.)

Proof: a key bought through the marketplace runs a model on the server; an
invalid or over-budget key is refused with the reason; usage is queryable.

## P3 -- Saleha's own model (the ecosystem's brain)

Goal: a model that is part of the ecosystem, not a borrowed one. Start from
the best measured local base (qwen3.5:4b, EVALS.md) and teach it what the
others lack: Saleha's tool-call format, its stage-reporting honesty, and
the refusal discipline.

- [ ] Data exporter: git-history fix pairs (wrong code -> patch + test
  proof), agent trajectories (think -> tool -> observation), and
  honesty/refusal cases -> JSONL. The corpus is this repo's own history.
- [ ] QLoRA fine-tune of the base on that data (laptop-scale data; cloud GPU
  if needed), Q4 quantize, ship as Ollama model `saleha:4b`.
- [ ] Evaluation gate: improvement is claimed only on the held-out hard
  suite, per the existing harness rules. If it does not beat the base
  there, it does not ship.
- [ ] Wire as the preferred model (smart_router, clone spec stage) only
  after the gate passes.

Proof: `saleha:4b` scores strictly higher than the base model on the
held-out suite, with the reproduce command in EVALS.md.

## P4 -- Ecosystem surface

- [ ] Landing sells both modes (Cloud subscription / free local download).
- [ ] Desktop ships bundled Python + local mode out of the box.
- [ ] Marketplace sells the subscription; payment -> key issuance -> P2.
- [ ] Feedback loop: with explicit permission, cloud runs feed the next
  model iteration -- a ledger, never a silent scrape.

Proof: a new user can go from landing page to a working Saleha in both
modes without asking anyone.

## Rules that do not change

- No fabricated success anywhere; every claim carries its proof.
- Local-first default; cloud is always explicit; `SALEHA_LOCAL_ONLY` never
  falls back.
- English in code, comments, docstrings and logs; no emoji.
- The honesty work (Phase E and its successors) continues alongside: a
  system that cannot tell what worked cannot improve itself.
