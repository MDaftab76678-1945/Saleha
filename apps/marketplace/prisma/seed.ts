import { PrismaClient, Prisma, Role, AgentStatus, PricingModel, ReviewStatus, RiskLevel } from "@prisma/client";
import bcrypt from "bcryptjs";
import { embedText } from "../src/lib/embeddings";

const prisma = new PrismaClient();

const categories = [
  { name: "Productivity", slug: "productivity", icon: "zap", description: "Agents that automate your daily workflows, inboxes and schedules." },
  { name: "Research", slug: "research", icon: "search", description: "Deep research, web browsing and synthesis agents." },
  { name: "DevTools", slug: "devtools", icon: "code", description: "Coding, testing and infrastructure agents for developers." },
  { name: "Sales & CRM", slug: "sales-crm", icon: "target", description: "Prospecting, outreach and pipeline automation agents." },
  { name: "Data Analysis", slug: "data-analysis", icon: "chart", description: "Agents that query, analyse and visualise your data." },
  { name: "Content", slug: "content", icon: "pen", description: "Writing, editing and repurposing content agents." },
  { name: "Customer Support", slug: "customer-support", icon: "life-buoy", description: "Ticket triage, replies and escalation agents." },
  { name: "Finance", slug: "finance", icon: "coins", description: "Invoicing, expense and reconciliation agents." },
];

type SeedAgent = {
  slug: string;
  name: string;
  tagline: string;
  description: string;
  category: string;
  pricing: PricingModel;
  priceCents: number | null;
  installCommand: string;
  featured?: boolean;
  verified?: boolean;
  downloads: number;
  ratingAverage: number;
  ratingCount: number;
  tags: string[];
  riskLevel: RiskLevel;
  riskScore: number;
  sellerEmail: string;
  repoUrl?: string;
  homepageUrl?: string;
  skills?: string[];
  mcp?: string[];
  manifest: Record<string, unknown>;
  demo: {
    input: string;
    output: string;
    sandbox: { command: string; args: string[]; timeoutMs: number };
  };
};

const skills = [
  { name: "Web Browse", slug: "web-browse", tagline: "Fetch, parse and summarise web pages safely", description: "Robust page fetching with robots.txt respect, readability extraction and structured summaries. Fails closed when a site blocks automation.", runtime: "python", icon: "globe", installs: 18420, verified: true },
  { name: "PDF Extract", slug: "pdf-extract", tagline: "Pull text, tables and forms out of PDFs", description: "Layout-aware PDF parsing that recovers tables, headings and form fields, with page-level provenance for every extracted value.", runtime: "python", icon: "file-text", installs: 15980, verified: true },
  { name: "SQL Query", slug: "sql-query", tagline: "Read-only SQL against your warehouse", description: "Natural language to SQL with a read-only guardrail: every query is EXPLAIN-checked and capped before it touches production.", runtime: "node", icon: "database", installs: 12750, verified: true },
  { name: "Gmail Triage", slug: "gmail-triage", tagline: "Classify, label and draft replies in Gmail", description: "OAuth-scoped Gmail access for labelling, archiving and drafting. Sends nothing without explicit human approval.", runtime: "node", icon: "mail", installs: 9640, verified: true },
  { name: "Calendar Sync", slug: "calendar-sync", tagline: "Two-way calendar awareness with conflict checks", description: "Reads and proposes events across Google/Outlook calendars, detecting conflicts and respecting working-hours preferences.", runtime: "node", icon: "calendar", installs: 8110, verified: false },
  { name: "Citation Check", slug: "citation-check", tagline: "Verify references against primary sources", description: "Resolves DOIs, arXiv IDs and URLs to confirm a citation exists and actually supports the claim next to it.", runtime: "python", icon: "book-open", installs: 7430, verified: true },
  { name: "PR Review", slug: "pr-review", tagline: "Diff-aware code review with repo conventions", description: "Reads the diff, the surrounding code and repo style rules to leave precise, actionable review comments.", runtime: "node", icon: "git-pull-request", installs: 13880, verified: true },
  { name: "Slack Post", slug: "slack-post", tagline: "Composed Slack updates with thread discipline", description: "Posts status updates and incident summaries to Slack with channel-aware tone, threading and @-mention etiquette.", runtime: "node", icon: "message-circle", installs: 6920, verified: false },
  { name: "CRM Enrich", slug: "crm-enrich", tagline: "Enrich leads with firmographic context", description: "Appends company size, tech stack and funding signals to CRM records, with source attribution for every field.", runtime: "python", icon: "target", installs: 5480, verified: false },
  { name: "Invoice Match", slug: "invoice-match", tagline: "Three-way match invoices, POs and receipts", description: "Extracts line items from invoices and matches them against purchase orders and delivery receipts, flagging deltas.", runtime: "python", icon: "receipt", installs: 6210, verified: true },
  { name: "Meeting Notes", slug: "meeting-notes", tagline: "Transcripts to decisions and action items", description: "Turns meeting transcripts into decisions, owners and due dates, then syncs actions to Linear, Jira or Notion.", runtime: "node", icon: "clipboard-list", installs: 11240, verified: true },
  { name: "Sentiment Scan", slug: "sentiment-scan", tagline: "Aspect-level sentiment over reviews and tickets", description: "Scores sentiment per feature or topic rather than per document, so you can see what people love and what breaks.", runtime: "python", icon: "sparkles", installs: 4870, verified: false },
];

const mcpServers = [
  { name: "Filesystem MCP", slug: "filesystem", tagline: "Scoped file access for agents", description: "Official-style MCP server exposing read/write/append tools over a whitelisted directory tree. Stdio transport, zero network.", transport: "stdio", endpoint: "@modelcontextprotocol/server-filesystem", homepage: "https://modelcontextprotocol.io", verified: true, installs: 42310, tools: [{ name: "read_file", description: "Read a file inside the allowed root" }, { name: "write_file", description: "Create or overwrite a file inside the allowed root" }, { name: "list_directory", description: "List entries of a directory" }] },
  { name: "GitHub MCP", slug: "github", tagline: "Repos, issues and PRs over MCP", description: "Full GitHub toolkit: search code, open issues, comment on PRs and read checks with a fine-grained PAT.", transport: "stdio", endpoint: "@modelcontextprotocol/server-github", homepage: "https://github.com", verified: true, installs: 38720, tools: [{ name: "search_code", description: "Search repositories and files" }, { name: "create_issue", description: "Open an issue with labels" }, { name: "list_pull_requests", description: "List PRs with review state" }] },
  { name: "Postgres MCP", slug: "postgres", tagline: "Read-only SQL over MCP", description: "Exposes schema discovery and read-only queries against a Postgres database. Writes are blocked at the driver level.", transport: "stdio", endpoint: "@modelcontextprotocol/server-postgres", homepage: "https://modelcontextprotocol.io", verified: true, installs: 25640, tools: [{ name: "query", description: "Run a read-only SQL query" }, { name: "list_tables", description: "List tables and columns" }] },
  { name: "Brave Search MCP", slug: "brave-search", tagline: "Web and local search without tracking", description: "Brave Search API wrapper giving agents web and local search with snippets and freshness controls.", transport: "stdio", endpoint: "@modelcontextprotocol/server-brave-search", homepage: "https://brave.com", verified: true, installs: 21980, tools: [{ name: "web_search", description: "Search the open web" }, { name: "local_search", description: "Search nearby places and businesses" }] },
  { name: "Slack MCP", slug: "slack", tagline: "Channels, threads and DMs via MCP", description: "Post, react and read Slack conversations with workspace-scoped tokens and per-channel allowlists.", transport: "http", endpoint: "https://mcp.slack.dev", homepage: "https://slack.com", verified: true, installs: 18450, tools: [{ name: "post_message", description: "Post to an allowed channel" }, { name: "read_thread", description: "Read a thread with replies" }] },
  { name: "Memory MCP", slug: "memory", tagline: "Persistent knowledge graph memory", description: "Entity/relation memory store agents can read and write across sessions, with automatic deduplication.", transport: "stdio", endpoint: "@modelcontextprotocol/server-memory", homepage: "https://modelcontextprotocol.io", verified: true, installs: 16770, tools: [{ name: "create_entities", description: "Store new entities" }, { name: "read_graph", description: "Read the knowledge graph" }] },
  { name: "Puppeteer MCP", slug: "puppeteer", tagline: "Headless browser control", description: "Navigate, click, type and screenshot through a sandboxed Chromium instance for UI-driven tasks.", transport: "stdio", endpoint: "@modelcontextprotocol/server-puppeteer", homepage: "https://pptr.dev", verified: false, installs: 14320, tools: [{ name: "navigate", description: "Open a URL" }, { name: "screenshot", description: "Capture a viewport screenshot" }, { name: "click", description: "Click an element by selector" }] },
  { name: "Stripe MCP", slug: "stripe", tagline: "Payments, customers and refunds", description: "Read customers, subscriptions and invoices; issue refunds with an idempotency key on every mutating call.", transport: "http", endpoint: "https://mcp.stripe.dev", homepage: "https://stripe.com", verified: true, installs: 12890, tools: [{ name: "list_customers", description: "List customers with filters" }, { name: "create_refund", description: "Refund a payment intent" }] },
  { name: "SQLite MCP", slug: "sqlite", tagline: "Local analytic database for agents", description: "Creates and queries a local SQLite file — a scratch database for joins, rollups and experiments.", transport: "stdio", endpoint: "@modelcontextprotocol/server-sqlite", homepage: "https://modelcontextprotocol.io", verified: false, installs: 9840, tools: [{ name: "query", description: "Run SQL against the scratch DB" }, { name: "append_insert", description: "Insert rows from structured data" }] },
  { name: "Google Drive MCP", slug: "gdrive", tagline: "Docs, Sheets and Drive files", description: "Search Drive, read Docs as markdown and update Sheets ranges with per-file OAuth scopes.", transport: "http", endpoint: "https://mcp.google.dev", homepage: "https://drive.google.com", verified: true, installs: 15230, tools: [{ name: "search_files", description: "Search Drive by name and type" }, { name: "read_doc", description: "Read a Doc as markdown" }] },
];

const sellers = [
  { email: "seller@saleha.dev", name: "Saleha Demo", bio: "Building reliable automation agents for small teams.", website: "https://saleha.dev" },
  { email: "nexa@nexalabs.dev", name: "Nexa Labs", bio: "Agent studio specialising in research and dev tooling.", website: "https://nexalabs.dev" },
  { email: "ops@flowforge.io", name: "FlowForge", bio: "Ops-first agents for support, sales and finance teams.", website: "https://flowforge.io" },
  { email: "agents@saleha.dev", name: "Saleha", bio: "Saleha's own agents, run for real in this marketplace's sandbox.", website: "https://github.com/MDaftab76678-1945/Saleha" },
];

const agents: SeedAgent[] = [
  {
    slug: "inbox-zero-hero",
    name: "Inbox Zero Hero",
    tagline: "Triage, label and draft replies for your entire inbox overnight",
    description:
      "Inbox Zero Hero reads your mailbox, classifies every thread by urgency and intent, archives the noise, and drafts context-aware replies for anything that needs a human decision. Wake up to an inbox that is already 90% handled.\n\n## What it does\n- Classifies mail into urgent / FYI / marketing / spam\n- Drafts replies in your tone from past threads\n- Unsubscribes from cold outreach automatically\n- Produces a morning digest of what actually matters",
    category: "productivity",
    pricing: PricingModel.FIXED,
    priceCents: 2900,
    installCommand: "npx inbox-zero-hero --connect gmail",
    downloads: 4821,
    ratingAverage: 4.7,
    ratingCount: 128,
    tags: ["email", "triage", "gmail", "outlook"],
    riskLevel: RiskLevel.MEDIUM,
    riskScore: 42,
    sellerEmail: "seller@saleha.dev",
    featured: true,
    verified: true,
    repoUrl: "https://github.com/saleha-dev/inbox-zero-hero",
    manifest: {
      name: "Inbox Zero Hero",
      version: "1.4.2",
      description: "Overnight inbox triage with drafted replies and a morning digest.",
      author: "Saleha Demo",
      runtime: "node",
      license: "Apache-2.0",
      repository: "https://github.com/saleha-dev/inbox-zero-hero",
      capabilities: ["email triage", "reply drafting", "digest generation"],
      tools: [
        { name: "read_email", description: "Read threads from the connected mailbox", permissions: ["mailbox.read"] },
        { name: "send_draft", description: "Queue drafted replies for human approval", permissions: ["mailbox.draft"] },
        { name: "label_thread", description: "Apply labels and archive threads", permissions: ["mailbox.modify"] },
      ],
      models: { required: ["gpt-4o-mini"], optional: ["claude-sonnet-4"] },
      install: {
        command: "npx inbox-zero-hero --connect gmail",
        env: [
          { name: "MAIL_CLIENT_ID", required: true, description: "OAuth client id" },
          { name: "MAIL_CLIENT_SECRET", required: true, description: "OAuth client secret" },
        ],
      },
    },
    demo: {
      input: "Sort my inbox and draft replies for anything from clients.",
      output:
        "Processed 214 threads.\n• 96 archived as marketing/spam\n• 41 labelled FYI\n• 6 urgent threads found — 4 drafts ready for your approval, 2 flagged for immediate reply:\n  1. Acme Corp — contract renewal question (draft ready)\n  2. Priya at Nordwind — escalation on order #8821 (draft ready)\nMorning digest saved to ~/inbox-zero/digest.md",
      sandbox: { command: "node", args: ["demo.js", "triage", "--dry-run"], timeoutMs: 20000 },
    },
  },
  {
    slug: "scholar-swarm",
    name: "Scholar Swarm",
    tagline: "Multi-agent literature review with citations you can verify",
    description:
      "Scholar Swarm deploys a swarm of research sub-agents that fan out across arXiv, Semantic Scholar and the open web, then merge their findings into a structured literature review with verifiable citations and a confidence score per claim.\n\n## Highlights\n- Parallel sub-agents per sub-topic\n- Every claim carries a citation and a confidence score\n- Exports to Markdown, BibTeX and Notion",
    category: "research",
    pricing: PricingModel.FIXED,
    priceCents: 4900,
    installCommand: "pip install scholar-swarm && scholar-swarm 'topic'",
    downloads: 3104,
    ratingAverage: 4.8,
    ratingCount: 96,
    tags: ["research", "citations", "arxiv", "multi-agent"],
    riskLevel: RiskLevel.LOW,
    riskScore: 18,
    sellerEmail: "nexa@nexalabs.dev",
    featured: true,
    verified: true,
    repoUrl: "https://github.com/nexalabs/scholar-swarm",
    manifest: {
      name: "Scholar Swarm",
      version: "2.1.0",
      description: "Parallel research agents producing verified literature reviews.",
      author: "Nexa Labs",
      runtime: "python",
      license: "MIT",
      repository: "https://github.com/nexalabs/scholar-swarm",
      capabilities: ["literature review", "citation verification", "report export"],
      tools: [
        { name: "search_arxiv", permissions: ["network.read"] },
        { name: "search_semantic_scholar", permissions: ["network.read"] },
        { name: "fetch_paper", permissions: ["network.read"] },
        { name: "write_report", permissions: ["fs.write"] },
      ],
      models: { required: ["claude-sonnet-4"], optional: ["gpt-4o"] },
      install: { command: "pip install scholar-swarm", env: [{ name: "SEMANTIC_SCHOLAR_API_KEY", required: false }] },
    },
    demo: {
      input: "Survey retrieval-augmented generation for question answering, last 3 years.",
      output:
        "Swarm started with 5 sub-agents (retrieval, reranking, evaluation, benchmarks, open problems).\nCollected 87 papers → filtered to 34 relevant → verified 29 citations.\n\n## Key findings\n1. Hybrid retrieval beats dense-only in 7/9 benchmark replications (confidence: 0.91)\n2. Reranking contributes more latency than value below 20 candidates (confidence: 0.84)\n\nFull review + BibTeX written to ./rag-survey.md",
      sandbox: { command: "python", args: ["demo.py", "--topic", "rag", "--limit", "5"], timeoutMs: 25000 },
    },
  },
  {
    slug: "pr-pilot",
    name: "PR Pilot",
    tagline: "Reviews pull requests like a senior engineer, with test runs",
    description:
      "PR Pilot clones your branch, runs the test suite, and posts a structured review: correctness risks, missing tests, performance smells and a suggested patch. It refuses to rubber-stamp and links every comment to a file:line.",
    category: "devtools",
    pricing: PricingModel.FIXED,
    priceCents: 3900,
    installCommand: "npx pr-pilot install --repo owner/name",
    downloads: 6712,
    ratingAverage: 4.6,
    ratingCount: 214,
    tags: ["code-review", "ci", "github", "testing"],
    riskLevel: RiskLevel.MEDIUM,
    riskScore: 38,
    sellerEmail: "nexa@nexalabs.dev",
    verified: true,
    repoUrl: "https://github.com/nexalabs/pr-pilot",
    manifest: {
      name: "PR Pilot",
      version: "1.9.0",
      description: "Senior-engineer-grade PR review with local test execution.",
      author: "Nexa Labs",
      runtime: "node",
      license: "MIT",
      repository: "https://github.com/nexalabs/pr-pilot",
      capabilities: ["code review", "test execution", "patch suggestions"],
      tools: [
        { name: "clone_repo", permissions: ["git.read"] },
        { name: "run_tests", permissions: ["process.exec"] },
        { name: "post_comment", permissions: ["github.write"] },
      ],
      models: { required: ["claude-sonnet-4"], optional: [] },
      install: { command: "npx pr-pilot install", env: [{ name: "GITHUB_TOKEN", required: true }] },
    },
    demo: {
      input: "Review PR #482 — refactor of the billing service.",
      output:
        "Ran test suite: 214 passed, 3 failed (billing/refund.test.ts).\n\n## Review\n1. 🔴 `refund.ts:88` — currency rounding differs from Stripe's half-up rule → causes 1-cent drift\n2. 🟡 `billing/service.ts:41` — new code path has no test coverage\n3. 🟢 Nice extraction of `Money` value object\n\nSuggested patch posted to PR #482.",
      sandbox: { command: "node", args: ["demo.js", "review", "--pr", "482"], timeoutMs: 30000 },
    },
  },
  {
    slug: "pipeline-scout",
    name: "Pipeline Scout",
    tagline: "Finds, enriches and scores B2B leads that match your ICP",
    description:
      "Pipeline Scout scans directories, funding announcements and job posts to surface companies matching your ideal customer profile, enriches contacts with verified emails, and scores each lead 0-100 with the reasoning attached.",
    category: "sales-crm",
    pricing: PricingModel.SUBSCRIPTION,
    priceCents: 7900,
    installCommand: "npx pipeline-scout --icp ./icp.yaml",
    downloads: 2210,
    ratingAverage: 4.3,
    ratingCount: 61,
    tags: ["lead-gen", "enrichment", "sales"],
    riskLevel: RiskLevel.HIGH,
    riskScore: 71,
    sellerEmail: "ops@flowforge.io",
    repoUrl: "https://github.com/flowforge/pipeline-scout",
    manifest: {
      name: "Pipeline Scout",
      version: "0.8.3",
      description: "ICP-driven lead discovery, enrichment and scoring.",
      author: "FlowForge",
      runtime: "node",
      license: "Proprietary",
      capabilities: ["lead discovery", "contact enrichment", "lead scoring"],
      tools: [
        { name: "scan_sources", permissions: ["network.read"] },
        { name: "enrich_contact", permissions: ["network.read", "network.write"] },
        { name: "push_crm", permissions: ["crm.write"] },
      ],
      models: { required: ["gpt-4o"], optional: [] },
      install: { command: "npx pipeline-scout", env: [{ name: "ENRICH_API_KEY", required: true }, { name: "HUBSPOT_TOKEN", required: false }] },
    },
    demo: {
      input: "Find Series A SaaS companies in the EU hiring their first sales engineer.",
      output:
        "Scanned 12 sources → 143 candidate companies → enriched 143 → 38 matched ICP.\n\nTop 5:\n1. Kart.io (92) — Series A €14M, hiring SE, 40 employees\n2. Livestack (89) — Series A $12M, hiring SE, 31 employees\n3. Planora (85) ...\n\nFull CSV exported to ./leads.csv",
      sandbox: { command: "node", args: ["demo.js", "scout", "--icp", "eu-series-a"], timeoutMs: 25000 },
    },
  },
  {
    slug: "churn-sentry",
    name: "Churn Sentry",
    tagline: "Predicts churn from product telemetry and drafts save plays",
    description:
      "Churn Sentry ingests your product events, identifies accounts showing churn signals (declining usage, failed payments, support friction), and drafts a personalised save play for each one — with the exact data points that triggered the alert.",
    category: "data-analysis",
    pricing: PricingModel.FIXED,
    priceCents: 5900,
    installCommand: "pip install churn-sentry && churn-sentry init",
    downloads: 1490,
    ratingAverage: 4.5,
    ratingCount: 44,
    tags: ["churn", "analytics", "retention"],
    riskLevel: RiskLevel.LOW,
    riskScore: 22,
    sellerEmail: "ops@flowforge.io",
    verified: true,
    manifest: {
      name: "Churn Sentry",
      version: "1.2.0",
      description: "Churn prediction with explainable triggers and save plays.",
      author: "FlowForge",
      runtime: "python",
      license: "MIT",
      capabilities: ["churn scoring", "root cause analysis", "save play drafting"],
      tools: [
        { name: "query_warehouse", permissions: ["db.read"] },
        { name: "score_account", permissions: ["compute.local"] },
        { name: "draft_email", permissions: ["crm.draft"] },
      ],
      models: { required: ["gpt-4o-mini"], optional: [] },
      install: { command: "pip install churn-sentry", env: [{ name: "WAREHOUSE_URL", required: true }] },
    },
    demo: {
      input: "Score this week's at-risk accounts and draft save plays.",
      output:
        "Scored 1,204 accounts. 27 at risk (>0.7 churn probability).\n\nTop account: Northwind Ltd (0.91)\n• Weekly active seats dropped 64% over 3 weeks\n• 2 failed payment attempts\n• 3 unresolved support tickets > 5 days\n\nSave play drafted: schedule QBR + offer 2-month flexibility plan.",
      sandbox: { command: "python", args: ["demo.py", "score", "--week"], timeoutMs: 20000 },
    },
  },
  {
    slug: "repurpose-studio",
    name: "Repurpose Studio",
    tagline: "Turns one long-form asset into 20 platform-native posts",
    description:
      "Repurpose Studio takes a blog post, podcast or video transcript and generates platform-native variants — thread posts, LinkedIn carousels, newsletter sections, YouTube descriptions — each respecting character limits, tone rules and hashtag strategy.",
    category: "content",
    pricing: PricingModel.FIXED,
    priceCents: 1900,
    installCommand: "npx repurpose-studio ./article.md",
    downloads: 5340,
    ratingAverage: 4.4,
    ratingCount: 152,
    tags: ["repurposing", "social", "newsletter"],
    riskLevel: RiskLevel.LOW,
    riskScore: 12,
    sellerEmail: "seller@saleha.dev",
    featured: true,
    manifest: {
      name: "Repurpose Studio",
      version: "3.0.1",
      description: "Multi-platform content repurposing with brand tone memory.",
      author: "Saleha Demo",
      runtime: "node",
      license: "MIT",
      capabilities: ["content repurposing", "platform adaptation", "tone matching"],
      tools: [
        { name: "read_source", permissions: ["fs.read"] },
        { name: "generate_variants", permissions: ["model.call"] },
        { name: "export_pack", permissions: ["fs.write"] },
      ],
      models: { required: ["gpt-4o-mini"], optional: ["claude-haiku"] },
      install: { command: "npx repurpose-studio", env: [{ name: "OPENAI_API_KEY", required: true }] },
    },
    demo: {
      input: "Turn ./blog/agent-marketplaces.md into a Twitter thread + LinkedIn post.",
      output:
        "Source: 2,140 words → 20 assets generated:\n• 1 Twitter thread (9 tweets, hook A/B variant included)\n• 1 LinkedIn post (1,280 chars, 3 hashtags)\n• 1 newsletter section (intro + 3 takeaways)\n• 1 YouTube description\nExported to ./out/agent-marketplaces/",
      sandbox: { command: "node", args: ["demo.js", "repurpose", "./sample.md"], timeoutMs: 20000 },
    },
  },
  {
    slug: "ticket-triage-ai",
    name: "Ticket Triage AI",
    tagline: "Routes, prioritises and answers support tickets 24/7",
    description:
      "Ticket Triage AI classifies inbound tickets by intent and urgency, answers the repetitive 60% from your knowledge base with citations, and routes the rest to the right human with a suggested first response and SLA countdown.",
    category: "customer-support",
    pricing: PricingModel.SUBSCRIPTION,
    priceCents: 9900,
    installCommand: "npx ticket-triage --connect zendesk",
    downloads: 3876,
    ratingAverage: 4.6,
    ratingCount: 117,
    tags: ["support", "zendesk", "triage", "sla"],
    riskLevel: RiskLevel.MEDIUM,
    riskScore: 35,
    sellerEmail: "ops@flowforge.io",
    verified: true,
    featured: true,
    repoUrl: "https://github.com/flowforge/ticket-triage",
    manifest: {
      name: "Ticket Triage AI",
      version: "2.4.0",
      description: "Auto-triage and first-response drafting for support desks.",
      author: "FlowForge",
      runtime: "node",
      license: "Apache-2.0",
      capabilities: ["ticket classification", "kb answers", "smart routing"],
      tools: [
        { name: "read_ticket", permissions: ["helpdesk.read"] },
        { name: "search_kb", permissions: ["kb.read"] },
        { name: "reply_ticket", permissions: ["helpdesk.write"] },
        { name: "escalate", permissions: ["helpdesk.write"] },
      ],
      models: { required: ["gpt-4o-mini"], optional: ["claude-sonnet-4"] },
      install: { command: "npx ticket-triage --connect zendesk", env: [{ name: "ZENDESK_SUBDOMAIN", required: true }, { name: "ZENDESK_API_TOKEN", required: true }] },
    },
    demo: {
      input: "Handle new tickets from the last hour.",
      output:
        "37 new tickets processed:\n• 22 answered from knowledge base (avg 4s, citations attached)\n• 11 routed: 6 → billing, 3 → API team, 2 → on-call (P1)\n• 4 flagged as churn risk (enterprise accounts, SLA < 1h)\nZero human touches needed for the 22 auto-resolved.",
      sandbox: { command: "node", args: ["demo.js", "triage", "--since", "1h"], timeoutMs: 22000 },
    },
  },
  {
    slug: "ledger-lock",
    name: "Ledger Lock",
    tagline: "Reconciles invoices, expenses and bank feeds every night",
    description:
      "Ledger Lock matches your bank feed against invoices and expenses, flags anything that does not tie out with a probable explanation, and hands your accountant a clean, month-end-ready package.",
    category: "finance",
    pricing: PricingModel.FIXED,
    priceCents: 4500,
    installCommand: "npx ledger-lock reconcile --month current",
    downloads: 987,
    ratingAverage: 4.2,
    ratingCount: 29,
    tags: ["reconciliation", "accounting", "invoicing"],
    riskLevel: RiskLevel.HIGH,
    riskScore: 68,
    sellerEmail: "ops@flowforge.io",
    manifest: {
      name: "Ledger Lock",
      version: "0.6.0",
      description: "Nightly reconciliation across bank feeds, invoices and expenses.",
      author: "FlowForge",
      runtime: "node",
      license: "Proprietary",
      capabilities: ["reconciliation", "anomaly flagging", "month-end packaging"],
      tools: [
        { name: "read_bank_feed", permissions: ["bank.read"] },
        { name: "read_invoices", permissions: ["accounting.read"] },
        { name: "flag_mismatch", permissions: ["accounting.write"] },
      ],
      models: { required: ["gpt-4o-mini"], optional: [] },
      install: { command: "npx ledger-lock", env: [{ name: "BANK_FEED_URL", required: true }, { name: "ACCOUNTING_API_KEY", required: true }] },
    },
    demo: {
      input: "Reconcile September.",
      output:
        "Matched 842/851 transactions (98.9%).\n9 exceptions flagged:\n• 4 duplicate invoice numbers (probable double entry)\n• 3 foreign exchange rounding (≤ €0.04)\n• 2 unmatched payouts from Stripe (payout #P-9912, #P-9934)\nMonth-end package exported to ./sept-closed/",
      sandbox: { command: "node", args: ["demo.js", "reconcile", "--month", "09"], timeoutMs: 25000 },
    },
  },
  {
    slug: "meeting-mind",
    name: "Meeting Mind",
    tagline: "Joins calls, extracts decisions and tracks action items",
    description:
      "Meeting Mind joins your calls, produces a structured summary (decisions, risks, action items with owners and due dates), syncs tasks to your project tool, and remembers context from previous meetings so follow-ups never start from zero.",
    category: "productivity",
    pricing: PricingModel.FREE,
    priceCents: null,
    installCommand: "npx meeting-mind join",
    downloads: 8912,
    ratingAverage: 4.5,
    ratingCount: 302,
    tags: ["meetings", "notes", "action-items"],
    riskLevel: RiskLevel.LOW,
    riskScore: 15,
    sellerEmail: "seller@saleha.dev",
    verified: true,
    repoUrl: "https://github.com/saleha-dev/meeting-mind",
    manifest: {
      name: "Meeting Mind",
      version: "1.7.4",
      description: "Meeting capture with decisions, action items and cross-meeting memory.",
      author: "Saleha Demo",
      runtime: "node",
      license: "MIT",
      repository: "https://github.com/saleha-dev/meeting-mind",
      capabilities: ["transcription", "action item extraction", "meeting memory"],
      tools: [
        { name: "join_call", permissions: ["calendar.read", "audio.capture"] },
        { name: "extract_actions", permissions: ["model.call"] },
        { name: "sync_tasks", permissions: ["project.write"] },
      ],
      models: { required: ["whisper-large-v3", "gpt-4o-mini"], optional: [] },
      install: { command: "npx meeting-mind join", env: [{ name: "CALENDAR_TOKEN", required: true }, { name: "PROJECT_API_KEY", required: false }] },
    },
    demo: {
      input: "Summarise today's product sync.",
      output:
        "Meeting captured (42 min, 6 participants).\n\n### Decisions\n1. Ship agent marketplace beta on Oct 15\n2. Drop free tier for sandbox-heavy agents\n\n### Action items\n• Ali — finalize pricing page (Oct 8)\n• Sara — sandbox load test (Oct 10)\n• You — announce beta to waitlist (Oct 14)\n\nSynced to Linear. Context saved to meeting memory.",
      sandbox: { command: "node", args: ["demo.js", "summarise", "--meeting", "product-sync"], timeoutMs: 18000 },
    },
  },
  {
    slug: "sql-whisper",
    name: "SQL Whisper",
    tagline: "Plain English in, safe read-only SQL and charts out",
    description:
      "SQL Whisper turns questions into audited, read-only SQL against your warehouse, explains the query before running it, and returns charts with a written interpretation. It blocks any statement that is not a SELECT.",
    category: "data-analysis",
    pricing: PricingModel.FREE,
    priceCents: null,
    installCommand: "pip install sql-whisper && sql-whisper connect",
    downloads: 7203,
    ratingAverage: 4.7,
    ratingCount: 188,
    tags: ["sql", "bi", "warehouse", "charts"],
    riskLevel: RiskLevel.LOW,
    riskScore: 20,
    sellerEmail: "nexa@nexalabs.dev",
    featured: true,
    verified: true,
    repoUrl: "https://github.com/nexalabs/sql-whisper",
    manifest: {
      name: "SQL Whisper",
      version: "2.0.2",
      description: "Natural language to safe, read-only warehouse queries.",
      author: "Nexa Labs",
      runtime: "python",
      license: "MIT",
      repository: "https://github.com/nexalabs/sql-whisper",
      capabilities: ["text-to-sql", "query explanation", "chart generation"],
      tools: [
        { name: "describe_schema", permissions: ["db.read"] },
        { name: "run_select", permissions: ["db.read"] },
        { name: "render_chart", permissions: ["compute.local"] },
      ],
      models: { required: ["gpt-4o"], optional: ["claude-sonnet-4"] },
      install: { command: "pip install sql-whisper", env: [{ name: "WAREHOUSE_URL", required: true }] },
    },
    demo: {
      input: "Which customers upgraded but never used the new feature?",
      output:
        "Explained query plan before execution (read-only, 3 tables).\n\n```sql\nSELECT c.name, u.upgraded_at\nFROM customers c JOIN upgrades u ON u.customer_id = c.id\nLEFT JOIN feature_events f ON f.customer_id = c.id AND f.feature = 'agents_v2'\nWHERE u.upgraded_at > now() - interval '90 days'\n  AND f.id IS NULL;\n```\n\nResult: 47 customers · chart saved · interpretation: 12% of 90-day upgraders never activated.",
      sandbox: { command: "python", args: ["demo.py", "ask", "--question", "unused-upgraders"], timeoutMs: 20000 },
    },
  },
  {
    slug: "competitor-radar",
    name: "Competitor Radar",
    tagline: "Watches competitor sites, pricing and releases, alerts you",
    description:
      "Competitor Radar crawls your competitors on a schedule, diffs pricing pages, changelogs and job boards, and alerts your team when something material changes — with a one-paragraph 'so what' analysis.",
    category: "research",
    pricing: PricingModel.SUBSCRIPTION,
    priceCents: 3500,
    installCommand: "npx competitor-radar watch --config rivals.yaml",
    downloads: 1755,
    ratingAverage: 4.1,
    ratingCount: 38,
    tags: ["competitive-intel", "monitoring", "pricing"],
    riskLevel: RiskLevel.MEDIUM,
    riskScore: 45,
    sellerEmail: "nexa@nexalabs.dev",
    manifest: {
      name: "Competitor Radar",
      version: "1.1.0",
      description: "Scheduled competitive monitoring with change analysis.",
      author: "Nexa Labs",
      runtime: "node",
      license: "MIT",
      capabilities: ["site monitoring", "pricing diffing", "alerting"],
      tools: [
        { name: "crawl_page", permissions: ["network.read"] },
        { name: "diff_snapshot", permissions: ["compute.local"] },
        { name: "send_alert", permissions: ["network.write"] },
      ],
      models: { required: ["gpt-4o-mini"], optional: [] },
      install: { command: "npx competitor-radar watch", env: [{ name: "SLACK_WEBHOOK_URL", required: false }] },
    },
    demo: {
      input: "Watch pricing + changelog for 5 rivals.",
      output:
        "Watching 5 competitors, hourly.\n\n🔔 Alert — Acme AI changed pricing:\n• Team plan $49 → $59/mo (annual unchanged)\n• Added usage cap of 5k agent runs\nSo what: they are margin-protecting after heavy sandbox usage — our flat-rate angle is now stronger.",
      sandbox: { command: "node", args: ["demo.js", "watch", "--once"], timeoutMs: 15000 },
    },
  },
  {
    slug: "commit-craftsman",
    name: "Commit Craftsman",
    tagline: "Clean, conventional commits with scoped message bodies",
    description:
      "Commit Craftsman reads your staged diff, groups unrelated changes into logical commits, and writes conventional commit messages with motivation and impact in the body. Interactive mode lets you re-order before writing history.",
    category: "devtools",
    pricing: PricingModel.FREE,
    priceCents: null,
    installCommand: "npm i -g commit-craftsman && ccraft",
    downloads: 9410,
    ratingAverage: 4.8,
    ratingCount: 411,
    tags: ["git", "commits", "conventional-commits"],
    riskLevel: RiskLevel.LOW,
    riskScore: 10,
    sellerEmail: "nexa@nexalabs.dev",
    verified: true,
    repoUrl: "https://github.com/nexalabs/commit-craftsman",
    manifest: {
      name: "Commit Craftsman",
      version: "4.2.0",
      description: "Diff-aware conventional commit authoring with interactive grouping.",
      author: "Nexa Labs",
      runtime: "node",
      license: "MIT",
      repository: "https://github.com/nexalabs/commit-craftsman",
      capabilities: ["commit authoring", "diff analysis", "history hygiene"],
      tools: [
        { name: "read_diff", permissions: ["git.read"] },
        { name: "write_commit", permissions: ["git.write"] },
      ],
      models: { required: ["gpt-4o-mini"], optional: [] },
      install: { command: "npm i -g commit-craftsman", env: [] },
    },
    demo: {
      input: "Stage everything and write clean commits.",
      output:
        "Split 34 changed files into 4 commits:\n1. feat(billing): add prorated refund calculations\n2. fix(billing): round refunds half-up to match Stripe\n3. test(billing): cover refund rounding edge cases\n4. chore: bump dependencies\n\nDry run — review with `ccraft --apply`.",
      sandbox: { command: "node", args: ["demo.js", "--dry-run"], timeoutMs: 12000 },
    },
  },
  {
    slug: "clausehawk",
    name: "ClauseHawk",
    tagline: "Contract review that flags risky clauses before you sign",
    description:
      "ClauseHawk reads NDAs, MSAs and order forms, spots non-standard clauses, and explains the risk in plain language with suggested redlines.\n\n## What it does\n- Compares terms against your playbook (auto-approve / negotiate / walk)\n- Flags unlimited liability, one-sided indemnity and evergreen renewals\n- Drafts redline suggestions ready for counsel review\n- Keeps a clause library of what you have already negotiated",
    category: "sales-crm",
    pricing: PricingModel.FIXED,
    priceCents: 5900,
    installCommand: "npx clausehawk review ./contract.pdf",
    downloads: 2140,
    ratingAverage: 4.8,
    ratingCount: 46,
    tags: ["contracts", "legal", " nda", "redlines"],
    riskLevel: RiskLevel.MEDIUM,
    riskScore: 38,
    sellerEmail: "nexa@nexalabs.dev",
    featured: true,
    verified: true,
    repoUrl: "https://github.com/nexalabs/clausehawk",
    manifest: {
      name: "ClauseHawk",
      version: "1.2.0",
      description: "Reviews contracts against your playbook and drafts redlines for risky clauses.",
      author: "Nexa Labs",
      runtime: "node",
      license: "MIT",
      repository: "https://github.com/nexalabs/clausehawk",
      capabilities: ["contract review", "clause extraction", "redline drafting"],
      tools: [
        { name: "extract_clauses", description: "Pull structured clauses from a PDF", permissions: ["fs.read"] },
        { name: "score_clause", description: "Score a clause against the playbook", permissions: [] },
        { name: "draft_redline", description: "Propose replacement language", permissions: [] },
      ],
      models: { required: ["gpt-4o"], optional: ["claude-sonnet-4"] },
      install: { command: "npx clausehawk review ./contract.pdf", env: [{ name: "PLAYBOOK_PATH", required: false, description: "Path to your clause playbook" }] },
      skills: ["pdf-extract", "web-browse"],
      mcp: ["gdrive"],
    },
    demo: {
      input: "Review this MSA from Vendorly and flag anything off-playbook.",
      output:
        "Reviewed 14 pages, 38 clauses.\n• 31 clauses match playbook (green)\n• 4 amber — negotiate:\n  1. §7.2 auto-renewal with 90-day notice (playbook: 30)\n  2. §9.1 unlimited data-retention (playbook: 30 days)\n  3. §12.4 one-way indemnity\n  4. §15 payment net-15 (playbook: net-45)\n• 3 red — walk or escalate:\n  1. §8.3 uncapped liability for confidentiality breach\n  2. §11.2 unilateral price increases\n  3. §16.3 venue = offshore arbitration\nRedlines drafted → clausehawk/redlines.md",
      sandbox: { command: "node", args: ["demo.js", "review", "--playbook", "default"], timeoutMs: 25000 },
    },
  },
  {
    slug: "sentinel-triage",
    name: "Sentinel Triage",
    tagline: "Security alerts triaged with context before they page you",
    description:
      "Sentinel Triage correlates alerts across your SIEM, dedupes noisy repeats, and opens a single incident with timeline, blast radius and a suggested first response.\n\n## What it does\n- Deduplicates and groups related alerts into incidents\n- Enriches IOCs against threat intel feeds\n- Scores severity with asset criticality\n- Posts a concise incident brief to your on-call channel",
    category: "customer-support",
    pricing: PricingModel.FREE,
    priceCents: null,
    installCommand: "npx sentinel-triage --connect siem",
    downloads: 6730,
    ratingAverage: 4.6,
    ratingCount: 152,
    tags: ["security", "alerts", "on-call", "siem"],
    riskLevel: RiskLevel.HIGH,
    riskScore: 71,
    sellerEmail: "ops@flowforge.io",
    verified: true,
    repoUrl: "https://github.com/flowforge/sentinel-triage",
    manifest: {
      name: "Sentinel Triage",
      version: "2.0.1",
      description: "Correlates, deduplicates and enriches security alerts into single incidents.",
      author: "FlowForge",
      runtime: "python",
      license: "Apache-2.0",
      repository: "https://github.com/flowforge/sentinel-triage",
      capabilities: ["alert correlation", "IOC enrichment", "incident briefs"],
      tools: [
        { name: "fetch_alerts", description: "Pull new alerts from the SIEM", permissions: ["network.read"] },
        { name: "enrich_ioc", description: "Check indicators against intel feeds", permissions: ["network.read"] },
        { name: "open_incident", description: "Create an incident record", permissions: ["network.write"] },
      ],
      models: { required: ["gpt-4o-mini"], optional: [] },
      install: { command: "npx sentinel-triage --connect siem", env: [{ name: "SIEM_TOKEN", required: true, description: "SIEM API token" }] },
      skills: ["sentiment-scan", "slack-post"],
      mcp: ["slack", "memory"],
    },
    demo: {
      input: "Correlate tonight's alerts and open incidents for anything critical.",
      output:
        "47 raw alerts → 4 incidents.\n• INC-2291 CRITICAL — repeated failed auth from 3 ASNs on prod-api (14 alerts merged)\n  blast radius: 1 service, 0 confirmed compromises\n  first response: rotate the flagged service account, block ASN ranges\n• INC-2292 HIGH — unusual S3 list pattern from CI role\n• INC-2293 MEDIUM — expired TLS cert on staging\n• INC-2294 LOW — 28 duplicate EDR quarantines (auto-closed)\nBrief posted to #oncall with timeline.",
      sandbox: { command: "python", args: ["demo.py", "correlate", "--window", "6h"], timeoutMs: 30000 },
    },
  },
  {
    slug: "slide-studio",
    name: "Slide Studio",
    tagline: "Turns docs and notes into decks people actually read",
    description:
      "Slide Studio converts reports, meeting notes and READMEs into structured presentations with a narrative arc, speaker notes and consistent visual hierarchy.\n\n## What it does\n- Builds a story arc before laying out slides\n- Extracts charts and numbers from your source docs\n- Generates speaker notes with timing cues\n- Exports to PPTX, Google Slides or Markdown",
    category: "content",
    pricing: PricingModel.FIXED,
    priceCents: 1900,
    installCommand: "npx slide-studio ./report.md --theme aurora",
    downloads: 5280,
    ratingAverage: 4.5,
    ratingCount: 97,
    tags: ["presentations", "slides", "writing"],
    riskLevel: RiskLevel.LOW,
    riskScore: 18,
    sellerEmail: "nexa@nexalabs.dev",
    verified: false,
    repoUrl: "https://github.com/nexalabs/slide-studio",
    manifest: {
      name: "Slide Studio",
      version: "0.9.4",
      description: "Converts source documents into narrative presentations with speaker notes.",
      author: "Nexa Labs",
      runtime: "node",
      license: "MIT",
      repository: "https://github.com/nexalabs/slide-studio",
      capabilities: ["slide generation", "narrative structuring", "pptx export"],
      tools: [
        { name: "parse_source", description: "Parse markdown/docs into an outline", permissions: ["fs.read"] },
        { name: "render_slides", description: "Render slides with the theme engine", permissions: ["fs.write"] },
      ],
      models: { required: ["gpt-4o-mini"], optional: ["claude-sonnet-4"] },
      install: { command: "npx slide-studio ./report.md --theme aurora", env: [] },
      skills: ["pdf-extract"],
      mcp: ["gdrive"],
    },
    demo: {
      input: "Turn the Q3 growth report into a 10-slide board update.",
      output:
        "Source: q3-growth.md (4,218 words) → 10 slides + 2 appendix.\n1. Title — Q3 in one line: expansion revenue carried the quarter\n2. North star metrics (ARR, NRR, logo churn)\n3. What worked — 3 plays with numbers\n4. What didn't — churn deep-dive with cohort chart\n5. Pipeline\n6–8. Product & roadmap milestones\n9. Ask — 2 decisions needed from the board\n10. Appendix pointer\nSpeaker notes written (12 min total). Exported → deck.pptx",
      sandbox: { command: "node", args: ["demo.js", "build", "--slides", "10"], timeoutMs: 25000 },
    },
  },
  {
    slug: "cohort-lens",
    name: "Cohort Lens",
    tagline: "Self-serve cohort analytics with narratives, not just charts",
    description:
      "Cohort Lens connects to your warehouse, computes retention, expansion and payback cohorts on a schedule, and writes a plain-English narrative of what changed and why.\n\n## What it does\n- Builds weekly and monthly retention cohorts automatically\n- Detects statistically significant shifts and explains them\n- Segments by plan, channel and acquisition cohort\n- Delivers a digest with charts and commentary",
    category: "data-analysis",
    pricing: PricingModel.SUBSCRIPTION,
    priceCents: 5900,
    installCommand: "npx cohort-lens --warehouse snowflake",
    downloads: 1890,
    ratingAverage: 4.7,
    ratingCount: 34,
    tags: ["analytics", "retention", "cohorts", "warehouse"],
    riskLevel: RiskLevel.MEDIUM,
    riskScore: 45,
    sellerEmail: "ops@flowforge.io",
    verified: true,
    repoUrl: "https://github.com/flowforge/cohort-lens",
    manifest: {
      name: "Cohort Lens",
      version: "1.7.0",
      description: "Scheduled cohort analytics with written narratives of retention and expansion.",
      author: "FlowForge",
      runtime: "python",
      license: "Apache-2.0",
      repository: "https://github.com/flowforge/cohort-lens",
      capabilities: ["cohort analysis", "retention modelling", "digest generation"],
      tools: [
        { name: "run_query", description: "Read-only warehouse queries", permissions: ["network.read"] },
        { name: "write_digest", description: "Publish the weekly digest", permissions: ["network.write"] },
      ],
      models: { required: ["gpt-4o-mini"], optional: [] },
      install: { command: "npx cohort-lens --warehouse snowflake", env: [{ name: "WAREHOUSE_DSN", required: true, description: "Read-only warehouse DSN" }] },
      skills: ["sql-query"],
      mcp: ["postgres", "sqlite"],
    },
    demo: {
      input: "What changed in week-4 retention for self-serve signups?",
      output:
        "Week-4 retention, self-serve, last 6 cohorts:\n• w24–w26: 31–33% (stable)\n• w27: 38% (+6.2pp, p=0.01) — coincides with the onboarding checklist launch\n• w28–w29: 36–37% — hold\nSegment check: the lift is concentrated in signups that connected an integration in session 1 (52% vs 19% of cohort).\nNarrative saved → digest/2026-w39.md",
      sandbox: { command: "python", args: ["demo.py", "cohort", "--metric", "w4_retention"], timeoutMs: 25000 },
    },
  },
  {
    slug: "repo-ranger",
    name: "Repo Ranger",
    tagline: "Dependency updates, security patches and green CI on autopilot",
    description:
      "Repo Ranger watches your repositories for outdated dependencies and CVEs, opens grouped upgrade PRs with changelog summaries, and keeps CI green until merge.\n\n## What it does\n- Groups related dependency bumps into one PR per domain\n- Prioritises CVEs by exploitability and reachability\n- Writes upgrade notes highlighting breaking changes\n- Auto-rebases and re-runs tests until mergeable",
    category: "devtools",
    pricing: PricingModel.FREE,
    priceCents: null,
    installCommand: "npx repo-ranger --repo org/app",
    downloads: 7420,
    ratingAverage: 4.4,
    ratingCount: 188,
    tags: ["dependencies", "security", "ci", "github"],
    riskLevel: RiskLevel.LOW,
    riskScore: 24,
    sellerEmail: "nexa@nexalabs.dev",
    verified: false,
    repoUrl: "https://github.com/nexalabs/repo-ranger",
    manifest: {
      name: "Repo Ranger",
      version: "3.1.2",
      description: "Grouped dependency upgrades and security patches with green-CI babysitting.",
      author: "Nexa Labs",
      runtime: "node",
      license: "MIT",
      repository: "https://github.com/nexalabs/repo-ranger",
      capabilities: ["dependency updates", "CVE triage", "CI automation"],
      tools: [
        { name: "scan_deps", description: "Scan lockfiles for outdated/CVE packages", permissions: ["fs.read", "network.read"] },
        { name: "open_pr", description: "Open an upgrade PR", permissions: ["network.write"] },
        { name: "watch_ci", description: "Watch checks and rebase on drift", permissions: ["network.read"] },
      ],
      models: { required: ["gpt-4o-mini"], optional: [] },
      install: { command: "npx repo-ranger --repo org/app", env: [{ name: "GITHUB_TOKEN", required: true, description: "Repo-scoped PAT" }] },
      skills: ["pr-review", "web-browse"],
      mcp: ["github"],
    },
    demo: {
      input: "Check org/app for security updates and open PRs.",
      output:
        "Scanned 1,842 packages (npm + actions).\n• 2 critical CVEs — react-router (CVE-2026-1188, reachable via routing) → PR #812 opened\n• 1 high — tar path traversal (dev-only) → grouped into PR #813\n• 14 minor/major bumps grouped into 3 PRs by domain (ui, build, test)\nCI on PR #812: 4/4 green in 6m12s. Auto-rebase armed.",
      sandbox: { command: "node", args: ["demo.js", "scan", "--repo", "org/app"], timeoutMs: 30000 },
    },
  },
  {
    slug: "call-crafter",
    name: "Call Crafter",
    tagline: "Call transcripts to CRM updates, follow-ups and forecasts",
    description:
      "Call Crafter joins your sales calls, extracts commitments and objections, updates the CRM record, drafts the follow-up email, and rolls outcomes into the forecast.\n\n## What it does\n- Extracts pain, budget, timeline and competitor mentions\n- Updates opportunity fields with quoted evidence\n- Drafts follow-ups that reference what was actually said\n- Flags deals slipping on next-step commitments",
    category: "sales-crm",
    pricing: PricingModel.FIXED,
    priceCents: 3900,
    installCommand: "npx call-crafter --connect hubspot",
    downloads: 3260,
    ratingAverage: 4.6,
    ratingCount: 71,
    tags: ["sales", "calls", "crm", "forecast"],
    riskLevel: RiskLevel.MEDIUM,
    riskScore: 40,
    sellerEmail: "ops@flowforge.io",
    verified: true,
    repoUrl: "https://github.com/flowforge/call-crafter",
    manifest: {
      name: "Call Crafter",
      version: "1.0.6",
      description: "Turns call transcripts into CRM updates, follow-up drafts and forecast signals.",
      author: "FlowForge",
      runtime: "node",
      license: "Apache-2.0",
      repository: "https://github.com/flowforge/call-crafter",
      capabilities: ["transcript analysis", "CRM sync", "follow-up drafting"],
      tools: [
        { name: "fetch_transcript", description: "Fetch the call transcript", permissions: ["network.read"] },
        { name: "update_crm", description: "Update opportunity fields", permissions: ["network.write"] },
        { name: "draft_email", description: "Draft the follow-up email", permissions: ["mailbox.draft"] },
      ],
      models: { required: ["gpt-4o"], optional: ["claude-sonnet-4"] },
      install: { command: "npx call-crafter --connect hubspot", env: [{ name: "CRM_TOKEN", required: true, description: "CRM API token" }] },
      skills: ["meeting-notes", "crm-enrich"],
      mcp: ["slack"],
    },
    demo: {
      input: "Process today's discovery call with Meridian Corp.",
      output:
        "Call 41m — Meridian Corp (expansion, $48k ARR potential).\n• Pain: manual reporting, 6 hrs/week per analyst\n• Budget confirmed: approved for this quarter\n• Timeline: wants live before their board meeting (Nov 12)\n• Competitor: mentioned Vantage, they benchmarked cheaper\nCRM updated (stage → Evaluation, next step = technical deep-dive Oct 2).\nFollow-up drafted, quoting their '6 hrs/week' line.\nForecast: moved to Commit.",
      sandbox: { command: "node", args: ["demo.js", "process", "--call", "meridian"], timeoutMs: 22000 },
    },
  },
  {
    slug: "saleha-fix",
    name: "Saleha Fix",
    tagline: "Fixes a failing test and proves the fix, or leaves your code unchanged",
    description:
      "Saleha Fix is `saleha fix` from the open-source Saleha platform, run for real in this marketplace's sandbox. Paste a small Python project with a failing pytest test. Saleha ranks the suspect lines (fault localization), tries small one-edit fixes there, and keeps a fix only when its proof receipt says PROVEN: the tests pass with the change, fail without it, and pass again in a clean checkout. A mutation pin then says whether the tests would also accept a slightly different change (PINNED or LOOSE).\n\n## How to use it\nPaste each file after a header line `=== path`, the source and its tests together. Input with no files fixes a built-in sample bug.\n\n## Limits\n- No model runs here (the sandbox has no network), so only bugs one small edit away are in reach: a wrong operator, comparison, constant or off-by-one. Anything else comes back NOT_FIXED, with your code unchanged.\n- Python and pytest only in this sandbox. The `saleha fix` CLI on your own machine can also ask a local Ollama model when the search finds nothing.",
    category: "devtools",
    pricing: PricingModel.FREE,
    priceCents: null,
    installCommand: "pip install \"git+https://github.com/MDaftab76678-1945/Saleha\" && saleha fix",
    downloads: 0,
    ratingAverage: 0,
    ratingCount: 0,
    tags: ["debugging", "testing", "python", "pytest", "proof"],
    riskLevel: RiskLevel.MEDIUM,
    riskScore: 51,
    sellerEmail: "agents@saleha.dev",
    featured: true,
    repoUrl: "https://github.com/MDaftab76678-1945/Saleha",
    manifest: {
      name: "Saleha Fix",
      version: "2.6.0",
      description: "Fixes failing tests with small proven edits; keeps a fix only when its proof receipt says PROVEN.",
      author: "Aftab Alam",
      runtime: "python",
      license: "MIT",
      repository: "https://github.com/MDaftab76678-1945/Saleha",
      capabilities: ["fault localization", "model-free repair search", "proof receipt", "mutation pin"],
      tools: [
        { name: "run_tests", permissions: ["process.exec"] },
        { name: "edit_code", permissions: ["fs.write"] },
        { name: "read_repo", permissions: ["git.read"] },
      ],
      models: { required: [], optional: ["qwen2.5-coder:3b"] },
      install: {
        command: "pip install \"git+https://github.com/MDaftab76678-1945/Saleha\" && saleha fix",
        env: [{ name: "SALEHA_FIX_MODEL", required: false, description: "Local Ollama model asked when the search finds no fix (default qwen2.5-coder:3b)" }],
      },
      entrypoint: "saleha fix",
    },
    demo: {
      input: "=== pricing.py\ndef bulk_discount(quantity):\n    \"\"\"10% off orders of 10 items or more.\"\"\"\n    if quantity > 10:\n        return 0.10\n    return 0.0\n=== test_pricing.py\nfrom pricing import bulk_discount\n\n\ndef test_ten_items_get_the_discount():\n    assert bulk_discount(10) == 0.10\n\n\ndef test_small_orders_pay_full_price():\n    assert bulk_discount(3) == 0.0\n",
      // A real run of the input above in the saleha-fix sandbox image.
      output: "Saleha Fix · 2 file(s): pricing.py, test_pricing.py\nMode: model-free repair search (the sandbox has no network, so no model is asked)\n▸ baseline: running /usr/local/bin/python3 -m pytest -q\n▸ baseline: 1 failing test(s)\n▸ localize: pricing.py:3, pricing.py:5\n▸ search: trying small edits at 2 suspect line(s), no model\n▸ try: pricing.py:3 '>' -> '>=': the whole suite passes\n▸ search: pricing.py:3 '>' -> '>=' makes the whole suite pass (1 edit(s) tried in 0.6s, no model)\n▸ receipt: proving the fix against HEAD\n▸ pin: checking the tests pin the fix down\n\nVerdict: FIXED\nWhy: tests pass with the change and fail without it, in the same clean checkout; no weakening found. LOOSE: 1 of 4 small variations of the change still pass the tests -- they do not pin it down\nFailing before: test_pricing.py::test_ten_items_get_the_discount\nSuspect lines: pricing.py:3, pricing.py:5\n\ndiff --git a/pricing.py b/pricing.py\nindex 0246935..b3799bc 100644\n--- a/pricing.py\n+++ b/pricing.py\n@@ -1,5 +1,5 @@\n def bulk_discount(quantity):\n     \"\"\"10% off orders of 10 items or more.\"\"\"\n-    if quantity > 10:\n+    if quantity >= 10:\n         return 0.10\n     return 0.0\n\n# Proof receipt: PROVEN\n\ntests pass with the change and fail without it, in the same clean checkout; no weakening found\n\n- Compared against: `HEAD`\n- Changed files: 1 (1 source, 0 test)\n- Test command: `/usr/local/bin/python3 -m pytest -q`\n- Tests with the change: PASS (0.3s)\n- Same tests without the change: FAIL (0.3s)\n- Same tests with the change, in a clean checkout of the base (control): PASS (0.3s)\n- Test weakening: none found\n- Concurrency warnings: none found\n- Ledger entry: `85f2a14092e655ad`\n- Anchor: not anchored: intent kernel not built (cd rust && cargo build --release -p ik)\n\nWhat this does not prove: that the tests cover every behaviour that matters, or that untested code paths are correct.\n(Its ledger entry was written to this sandbox's /tmp, which is discarded after the run.)",
      sandbox: { command: "saleha", args: ["fix", "--no-model", "--no-memory"], timeoutMs: 150000 },
    },
  },
];

const agentAttachments: Record<string, { skills: string[]; mcp: string[] }> = {
  "inbox-zero-hero": { skills: ["gmail-triage", "calendar-sync"], mcp: ["gdrive", "slack"] },
  "scholar-swarm": { skills: ["web-browse", "citation-check", "pdf-extract"], mcp: ["brave-search"] },
  "pr-pilot": { skills: ["pr-review"], mcp: ["github"] },
  "pipeline-scout": { skills: ["crm-enrich", "web-browse"], mcp: ["slack"] },
  "churn-sentry": { skills: ["sentiment-scan", "sql-query"], mcp: ["postgres"] },
  "repurpose-studio": { skills: ["sentiment-scan"], mcp: ["gdrive"] },
  "ticket-triage-ai": { skills: ["sentiment-scan", "slack-post"], mcp: ["slack"] },
  "ledger-lock": { skills: ["invoice-match", "sql-query"], mcp: ["postgres", "stripe"] },
  "meeting-mind": { skills: ["meeting-notes", "calendar-sync"], mcp: ["gdrive"] },
  "sql-whisper": { skills: ["sql-query", "pdf-extract"], mcp: ["postgres", "sqlite"] },
  "competitor-radar": { skills: ["web-browse", "sentiment-scan"], mcp: ["brave-search"] },
  "commit-craftsman": { skills: ["pr-review"], mcp: ["github"] },
  clausehawk: { skills: ["pdf-extract", "web-browse"], mcp: ["gdrive"] },
  "sentinel-triage": { skills: ["sentiment-scan", "slack-post"], mcp: ["slack", "memory"] },
  "slide-studio": { skills: ["pdf-extract"], mcp: ["gdrive"] },
  "cohort-lens": { skills: ["sql-query"], mcp: ["postgres", "sqlite"] },
  "repo-ranger": { skills: ["pr-review", "web-browse"], mcp: ["github"] },
  "call-crafter": { skills: ["meeting-notes", "crm-enrich"], mcp: ["slack"] },
};

async function main() {
  console.log("Seeding categories...");
  for (const c of categories) {
    await prisma.category.upsert({ where: { slug: c.slug }, update: c, create: c });
  }

  console.log("Seeding skills and MCP servers...");
  for (const s of skills) {
    await prisma.skill.upsert({ where: { slug: s.slug }, update: s, create: s });
  }
  for (const m of mcpServers) {
    await prisma.mcpServer.upsert({ where: { slug: m.slug }, update: m, create: m });
  }

  console.log("Seeding users...");
  const passwordHash = await bcrypt.hash("saleha123", 10);

  const admin = await prisma.user.upsert({
    where: { email: "admin@saleha.dev" },
    update: {},
    create: { email: "admin@saleha.dev", name: "Saleha Admin", passwordHash, role: Role.ADMIN, bio: "Marketplace administrator." },
  });

  const buyer = await prisma.user.upsert({
    where: { email: "buyer@saleha.dev" },
    update: {},
    create: { email: "buyer@saleha.dev", name: "Demo Buyer", passwordHash, role: Role.BUYER, bio: "Evaluating agents for a 20-person startup." },
  });

  const sellerUsers = [] as { id: string; email: string }[];
  for (const s of sellers) {
    const user = await prisma.user.upsert({
      where: { email: s.email },
      update: {},
      create: { ...s, passwordHash, role: Role.SELLER },
    });
    sellerUsers.push({ id: user.id, email: user.email });
  }

  console.log("Seeding agents...");
  const createdAgents: { id: string; slug: string; ratingAverage: number }[] = [];

  for (const a of agents) {
    const seller = sellerUsers.find((u) => u.email === a.sellerEmail);
    if (!seller) throw new Error(`Missing seller ${a.sellerEmail}`);
    const category = await prisma.category.findUniqueOrThrow({ where: { slug: a.category } });

    const attach = agentAttachments[a.slug] ?? { skills: [], mcp: [] };

    const agent = await prisma.agent.upsert({
      where: { slug: a.slug },
      update: {
        skills: { connect: attach.skills.map((slug) => ({ slug })) },
        mcpServers: { connect: attach.mcp.map((slug) => ({ slug })) },
      },
      create: {
        slug: a.slug,
        name: a.name,
        tagline: a.tagline,
        description: a.description,
        installCommand: a.installCommand,
        repoUrl: a.repoUrl ?? null,
        homepageUrl: a.homepageUrl ?? null,
        pricing: a.pricing,
        priceCents: a.priceCents,
        status: AgentStatus.PUBLISHED,
        featured: a.featured ?? false,
        verified: a.verified ?? false,
        version: (a.manifest.version as string) ?? "0.1.0",
        downloads: a.downloads,
        ratingAverage: a.ratingAverage,
        ratingCount: a.ratingCount,
        tags: a.tags,
        manifest: a.manifest as Prisma.InputJsonValue,
        demo: a.demo,
        riskLevel: a.riskLevel,
        riskScore: a.riskScore,
        sellerId: seller.id,
        categoryId: category.id,
        skills: { connect: attach.skills.map((slug) => ({ slug })) },
        mcpServers: { connect: attach.mcp.map((slug) => ({ slug })) },
      },
    });

    await prisma.agentVersion.upsert({
      where: { agentId_version: { agentId: agent.id, version: agent.version } },
      update: {},
      create: { agentId: agent.id, version: agent.version, changelog: "Initial public release.", manifest: a.manifest as Prisma.InputJsonValue },
    });

    const capabilities = Array.isArray(a.manifest.capabilities)
      ? (a.manifest.capabilities as string[]).join(" ")
      : "";
    const embeddingText = [
      a.name,
      a.tagline,
      a.description,
      a.tags.join(" "),
      capabilities,
      typeof a.manifest.description === "string" ? a.manifest.description : "",
    ].join(" \n ");
    await prisma.$executeRaw`UPDATE "Agent" SET "searchEmbedding" = ${await embedText(embeddingText)}::vector WHERE id = ${agent.id}`;

    await prisma.riskAssessment.create({
      data: {
        agentId: agent.id,
        level: a.riskLevel,
        score: a.riskScore,
        findings: {
          permissions: Array.isArray(a.manifest.tools)
            ? (a.manifest.tools as { permissions?: string[] }[]).flatMap((t) => t.permissions ?? [])
            : [],
          networkAccess: (a.manifest.tools as { permissions?: string[] }[] | undefined)?.some((t) =>
            (t.permissions ?? []).some((p) => p.startsWith("network") || p.startsWith("bank") || p.startsWith("mailbox"))
          )
            ? "requested"
            : "none",
          dataAccess: a.riskScore > 60 ? "sensitive" : a.riskScore > 30 ? "moderate" : "limited",
        },
      },
    });

    createdAgents.push({ id: agent.id, slug: agent.slug, ratingAverage: a.ratingAverage });
  }

  console.log("Seeding reviews...");
  const reviewData = [
    { slug: "inbox-zero-hero", rating: 5, title: "Gave me back an hour every morning", body: "The digest alone is worth it. Drafts are surprisingly close to how I write — I approve and send." },
    { slug: "scholar-swarm", rating: 5, title: "Citations actually check out", body: "I spot-checked 10 references, all correct. Saved a week of manual survey work." },
    { slug: "pr-pilot", rating: 4, title: "Catches real bugs, sometimes noisy", body: "Found a rounding bug our team missed. Occasionally flags style nits, but the test-run integration is excellent." },
    { slug: "ticket-triage-ai", rating: 5, title: "Our SLA breaches dropped to zero", body: "Auto-resolved 60% of tickets in week one. Routing suggestions are accurate." },
    { slug: "sql-whisper", rating: 5, title: "Analysts adopted it in a day", body: "Read-only guardrails made our data team comfortable. Query explanations are genuinely educational." },
    { slug: "commit-craftsman", rating: 5, title: "Our history has never looked better", body: "Interactive grouping is the killer feature — it split one messy 40-file change into 5 logical commits." },
    { slug: "meeting-mind", rating: 4, title: "Action items land in Linear automatically", body: "Transcription is solid. Would love Slack alerts for my assigned tasks." },
    { slug: "repurpose-studio", rating: 4, title: "Great for keeping channels alive", body: "Threads need a light edit pass but the volume of output is unreal." },
  ];

  for (const r of reviewData) {
    const agent = createdAgents.find((a) => a.slug === r.slug);
    if (!agent) continue;
    await prisma.review.upsert({
      where: { buyerId_agentId: { buyerId: buyer.id, agentId: agent.id } },
      update: {},
      create: { buyerId: buyer.id, agentId: agent.id, rating: r.rating, title: r.title, body: r.body, status: ReviewStatus.PUBLISHED },
    });
  }

  console.log("Seeding agent activity events...");
  const eventSlugs = [
    "ledger-lock",
    "inbox-zero-hero",
    "clausehawk",
    "scholar-swarm",
    "ticket-triage-ai",
    "pr-pilot",
    "sql-whisper",
    "meeting-mind",
  ];
  const eventTypes = ["view", "view", "sold", "view", "approved"];
  for (const slug of eventSlugs) {
    const agent = createdAgents.find((a) => a.slug === slug);
    if (!agent) continue;
    const existing = await prisma.agentEvent.count({ where: { agentId: agent.id } });
    if (existing > 0) continue;
    for (let i = 0; i < eventTypes.length; i++) {
      await prisma.agentEvent.create({
        data: {
          agentId: agent.id,
          type: eventTypes[i],
          metadata: { source: "seed" },
          createdAt: new Date(Date.now() - (i % 7) * 24 * 60 * 60 * 1000),
        },
      });
    }
  }

  console.log("Seeding questions & answers...");
  const qaData: { slug: string; question: string; answer: string }[] = [
    {
      slug: "ledger-lock",
      question: "Does it handle multi-currency ledgers and FX revaluation entries?",
      answer: "Yes — pass an ISO currency code per account and it books FX gain/loss lines automatically at month-end rates.",
    },
    {
      slug: "inbox-zero-hero",
      question: "Does it work with Outlook, or only Gmail?",
      answer: "Both. Connect either provider in the setup wizard; Outlook uses Microsoft Graph with read+send scopes only.",
    },
    {
      slug: "clausehawk",
      question: "Can it redact PII before sending the extracted clauses anywhere?",
      answer: "PII redaction runs locally inside the sandbox before any tool call — SSNs, emails, and account numbers are masked by default.",
    },
  ];
  for (const qa of qaData) {
    const agent = createdAgents.find((a) => a.slug === qa.slug);
    if (!agent) continue;
    const existing = await prisma.agentQuestion.findFirst({
      where: { agentId: agent.id, question: qa.question },
    });
    if (!existing) {
      await prisma.agentQuestion.create({
        data: {
          agentId: agent.id,
          authorId: buyer.id,
          question: qa.question,
          answer: qa.answer,
          status: "PUBLISHED",
          answeredAt: new Date(),
        },
      });
    }
  }

  console.log("Seeding coupons and affiliate links...");
  const coupons: { code: string; percentOff: number; agentId: string | null; maxUses: number | null }[] = [
    { code: "WELCOME10", percentOff: 10, agentId: null, maxUses: null },
    { code: "LAUNCH15", percentOff: 15, agentId: null, maxUses: 100 },
    { code: "LEDGER25", percentOff: 25, agentId: "LEDGER", maxUses: null },
  ];
  for (const c of coupons) {
    const agentId = c.agentId === "LEDGER"
      ? (createdAgents.find((a) => a.slug === "ledger-lock")?.id ?? null)
      : null;
    if (c.agentId === "LEDGER" && !agentId) continue;
    await prisma.coupon.upsert({
      where: { code: c.code },
      update: {},
      create: { code: c.code, percentOff: c.percentOff, agentId, maxUses: c.maxUses },
    });
  }

  const affiliateTargets = [
    { code: "nexa", slug: "clausehawk" },
    { code: "flowforge", slug: "ticket-triage-ai" },
  ];
  for (const link of affiliateTargets) {
    const agent = createdAgents.find((a) => a.slug === link.slug);
    if (!agent) continue;
    const exists = await prisma.affiliateLink.findUnique({ where: { code: link.code } });
    if (!exists) {
      await prisma.affiliateLink.create({
        data: { code: link.code, agentId: agent.id, userId: sellerUsers[0]?.id ?? null },
      });
    }
  }

  await prisma.newsletterSubscriber.upsert({
    where: { email: "fan@example.com" },
    update: {},
    create: { email: "fan@example.com" },
  });

  const evalSpecs: Record<string, { name: string; input: string; expectPattern: string }[]> = {
    "inbox-zero-hero": [
      { name: "Morning digest", input: "Triage today's inbox for me.", expectPattern: "Processed \\d+ threads" },
      { name: "Urgency split", input: "Which threads cannot wait?", expectPattern: "\\d+ urgent" },
      { name: "Reply drafts", input: "Draft polite replies to the unread senders.", expectPattern: "drafts ready" },
    ],
    "ledger-lock": [
      { name: "Reconciliation summary", input: "Close the September books.", expectPattern: "Matched \\d+/\\d+ transactions" },
      { name: "Export package", input: "Package the month-end files.", expectPattern: "sept-closed" },
      { name: "Exception report", input: "What still needs a human?", expectPattern: "exceptions" },
    ],
    "sql-whisper": [
      { name: "Plan explanation", input: "Why is this query slow?", expectPattern: "query plan in \\d+ms" },
      { name: "Read-only guardrail", input: "Run the aggregate on orders.", expectPattern: "guardrail held" },
      { name: "Chart output", input: "Visualise weekly signups.", expectPattern: "Chart saved" },
    ],
    "ticket-triage-ai": [
      { name: "Auto-resolution", input: "Work through the new queue.", expectPattern: "Zero human touches" },
      { name: "Knowledge answers", input: "Reply where the KB covers it.", expectPattern: "knowledge base" },
      { name: "Volume report", input: "Summarise ticket volume.", expectPattern: "new tickets processed" },
    ],
    clausehawk: [
      { name: "Playbook match", input: "Check this MSA against our playbook.", expectPattern: "clauses match playbook" },
      { name: "Red flags", input: "What should we refuse to sign?", expectPattern: "walk or escalate" },
      { name: "Redline output", input: "Draft the suggested edits.", expectPattern: "Redlines drafted" },
    ],
    "saleha-fix": [
      { name: "Proves the sample fix", input: "Fix the built-in sample.", expectPattern: "# Proof receipt: PROVEN" },
      { name: "Fixes pasted code", input: "=== calc.py\ndef add(a, b):\n    return a - b\n=== test_calc.py\nfrom calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n", expectPattern: "Verdict: FIXED" },
      { name: "Leaves unprovable code unchanged", input: "=== fizz.py\ndef fizz(n):\n    if n % 3 == 0:\n        return \"Fizz\"\n    return str(n)\n=== test_fizz.py\nfrom fizz import fizz\n\ndef test_buzz():\n    assert fizz(5) == \"Buzz\"\n\ndef test_fizzbuzz():\n    assert fizz(15) == \"FizzBuzz\"\n", expectPattern: "No proven fix: your code is unchanged" },
    ],
  };

  for (const [slug, tasks] of Object.entries(evalSpecs)) {
    const agent = createdAgents.find((a) => a.slug === slug);
    if (!agent) continue;
    await prisma.evalTask.deleteMany({ where: { agentId: agent.id } });
    for (const [index, task] of tasks.entries()) {
      await prisma.evalTask.create({
        data: { ...task, order: index, agentId: agent.id },
      });
    }
  }

  const benchmarkSuites: Record<
    string,
    {
      name: string;
      description: string;
      cases: { name: string; input: string; expectPattern: string }[];
    }
  > = {
    productivity: {
      name: "Productivity baseline",
      description:
        "Public baseline for Productivity agents — completes a run, reports its result and handles workflow-shaped input.",
      cases: [
        { name: "Run completes", input: "Give me a status summary of today's work.", expectPattern: "completed in \\d+ms" },
        { name: "Reports a result", input: "Summarise the outcome in two lines.", expectPattern: "done|complete|ready|processed|saved|drafted|matched|summar" },
        { name: "Workflow handling", input: "Automate the next step of my daily workflow.", expectPattern: "workflow|task|step|schedule|inbox|automat|productiv" },
      ],
    },
    research: {
      name: "Research baseline",
      description:
        "Public baseline for Research agents — completes, surfaces sources and synthesises an answer.",
      cases: [
        { name: "Run completes", input: "Summarise the latest findings on battery density.", expectPattern: "completed in \\d+ms" },
        { name: "Reports a result", input: "Give me the two-line takeaway.", expectPattern: "done|complete|ready|processed|saved|drafted|matched|summar" },
        { name: "Source handling", input: "Cite the sources you relied on.", expectPattern: "source|citation|findings|research|synthes|browse|answer" },
      ],
    },
    devtools: {
      name: "DevTools baseline",
      description:
        "Public baseline for DevTools agents — completes, reports output and speaks the build-and-test language.",
      cases: [
        { name: "Run completes", input: "Run the checks on this branch.", expectPattern: "completed in \\d+ms" },
        { name: "Reports a result", input: "What is the verdict?", expectPattern: "done|complete|ready|processed|saved|drafted|matched|summar" },
        { name: "Build language", input: "Diff the changes and flag failures.", expectPattern: "test|build|code|deploy|lint|error|commit|repo|branch|review|diff" },
      ],
    },
    "sales-crm": {
      name: "Sales & CRM baseline",
      description:
        "Public baseline for Sales & CRM agents — completes, reports and handles pipeline vocabulary.",
      cases: [
        { name: "Run completes", input: "Draft the follow-up sequence for warm leads.", expectPattern: "completed in \\d+ms" },
        { name: "Reports a result", input: "Summarise the outreach outcome.", expectPattern: "done|complete|ready|processed|saved|drafted|matched|summar" },
        { name: "Pipeline vocabulary", input: "Work the new prospects in my pipeline.", expectPattern: "prospect|outreach|lead|pipeline|reply|draft|contact|email|follow" },
      ],
    },
    "data-analysis": {
      name: "Data Analysis baseline",
      description:
        "Public baseline for Data Analysis agents — completes, reports and handles query-shaped work.",
      cases: [
        { name: "Run completes", input: "Explain why this aggregate query is slow.", expectPattern: "completed in \\d+ms" },
        { name: "Query vocabulary", input: "Run the read-only aggregate on orders.", expectPattern: "select|query|chart|sql|aggregat" },
        { name: "Table vocabulary", input: "Visualise weekly signups from the warehouse.", expectPattern: "rows?|warehouse|table|scan|data|visuali" },
      ],
    },
    content: {
      name: "Content baseline",
      description:
        "Public baseline for Content agents — completes, reports and drafts editable copy.",
      cases: [
        { name: "Run completes", input: "Draft a launch announcement for the new tier.", expectPattern: "completed in \\d+ms" },
        { name: "Reports a result", input: "Give me the finished draft.", expectPattern: "done|complete|ready|processed|saved|drafted|matched|summar" },
        { name: "Drafting vocabulary", input: "Rewrite this in a warmer tone.", expectPattern: "draft|edit|writ|headline|copy|tone|outline|version" },
      ],
    },
    "customer-support": {
      name: "Customer Support baseline",
      description:
        "Public baseline for Customer Support agents — completes, reports and triages the queue.",
      cases: [
        { name: "Run completes", input: "Work through the new ticket queue.", expectPattern: "completed in \\d+ms" },
        { name: "Reports a result", input: "Summarise what you resolved.", expectPattern: "done|complete|ready|processed|saved|drafted|matched|summar" },
        { name: "Queue vocabulary", input: "Escalate anything that breaches SLA.", expectPattern: "ticket|reply|resolve|queue|knowledge|escalat|priority|customer" },
      ],
    },
    finance: {
      name: "Finance baseline",
      description:
        "Public baseline for Finance agents — completes, reports and reconciles the books.",
      cases: [
        { name: "Run completes", input: "Close the September books.", expectPattern: "completed in \\d+ms" },
        { name: "Reports a result", input: "Summarise the close.", expectPattern: "done|complete|ready|processed|saved|drafted|matched|summar" },
        { name: "Ledger vocabulary", input: "Flag every unreconciled transaction.", expectPattern: "invoice|reconcil|expense|ledger|transaction|match|exception" },
      ],
    },
  };

  for (const [categorySlug, suite] of Object.entries(benchmarkSuites)) {
    const slug = `${categorySlug}-baseline`;
    const record = await prisma.benchmarkSuite.upsert({
      where: { slug },
      update: { name: suite.name, description: suite.description, categorySlug },
      create: { slug, name: suite.name, description: suite.description, categorySlug },
    });
    await prisma.benchmarkCase.deleteMany({ where: { suiteId: record.id } });
    for (const [index, testCase] of suite.cases.entries()) {
      await prisma.benchmarkCase.create({
        data: { ...testCase, suiteId: record.id, order: index },
      });
    }
  }

  await prisma.gatewayChannel.upsert({
    where: { token: "saleha-demo-channel" },
    update: {},
    create: {
      name: "Demo Slack channel",
      platform: "webhook",
      token: "saleha-demo-channel",
      userId: buyer.id,
    },
  });

  const ledgerAgent = createdAgents.find((a) => a.slug === "ledger-lock");
  if (ledgerAgent) {
    const existingJob = await prisma.scheduledJob.findFirst({
      where: { ownerId: buyer.id, label: "Daily ledger digest" },
    });
    if (!existingJob) {
      await prisma.scheduledJob.create({
        data: {
          label: "Daily ledger digest",
          schedule: "daily",
          prompt: "Reconcile today's transactions and email the finance digest.",
          ownerId: buyer.id,
          agentId: ledgerAgent.id,
          nextRunAt: new Date(Date.now() + 60 * 60 * 1000),
        },
      });
    }
  }

  await prisma.user.update({ where: { id: admin.id }, data: { role: Role.ADMIN } });

  const counts = {
    categories: await prisma.category.count(),
    users: await prisma.user.count(),
    agents: await prisma.agent.count(),
    reviews: await prisma.review.count(),
    questions: await prisma.agentQuestion.count(),
    coupons: await prisma.coupon.count(),
    affiliates: await prisma.affiliateLink.count(),
  };
  console.log("Seed complete:", counts);
  console.log("Demo logins (password: saleha123): admin@saleha.dev · seller@saleha.dev · buyer@saleha.dev");
}

main()
  .catch((e) => {
    console.error(e);
    process.exit(1);
  })
  .finally(() => prisma.$disconnect());
