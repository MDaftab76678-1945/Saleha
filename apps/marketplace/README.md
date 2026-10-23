# Saleha Marketplace (`@saleha/marketplace`)

A Next.js storefront for production-ready autonomous agents: browse listings
that are manifest-verified, risk-scored and sandbox-tested, try each agent in
a sandbox before buying, and pay by card (Stripe) or x402.

Untrusted agent code never runs on the web server. Real runs execute in
Docker (network-restricted, read-only bind mount, cap-drop, pids/memory
limits -- see `src/lib/sandbox-exec.ts`). When Docker is unavailable the run
is labelled SIMULATED with deterministic output and is never graded as a
real result.

## Requirements

- Node.js 22+, pnpm (install from the repo root workspace)
- PostgreSQL (schema: `prisma/schema.prisma`, migrations: `prisma/migrations/`)
- Docker -- optional; needed only for REAL sandbox runs

## Setup

```bash
pnpm install                # from the repo root
cp .env.example .env        # then fill in the values (see below)
pnpm db:migrate
pnpm db:seed
pnpm dev                    # http://localhost:3002
```

## Environment variables

| Name | What it is for |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection string |
| `AUTH_SECRET` | Session/token signing secret (jose) |
| `APP_URL` | Base URL the app is served on (callbacks, webhooks) |
| `DEV_SHOW_RESET_LINK` | Dev-only: show the password-reset link instead of emailing |
| `NEXT_PUBLIC_APP_NAME` | Display name in the UI |
| `STRIPE_SECRET_KEY` | Stripe card payments (server side) |
| `STRIPE_WEBHOOK_SECRET` | Verifies Stripe webhooks |
| `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY` | Stripe checkout (browser side) |
| `X402_PAY_TO` | x402 (crypto) payment destination address |

`.env` is gitignored; only `.env.example` (names, no secrets) is committed.

## Tests

```bash
pnpm lint
pnpm typecheck
pnpm test:e2e               # Playwright
```

Note: `pnpm dev` serves on port 3002, while the e2e suite builds and starts a
production server on port 3000 (`playwright.config.ts`). Different ports on
purpose -- do not "fix" one to match the other without checking both.

## Local artifacts (gitignored, safe to delete)

- `.env` -- real secrets
- `sandbox/out/` -- per-run sandbox output directories
- `run-server.log` -- dev-server log
