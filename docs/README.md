# DealerAI OS — Product Documentation

> **An autonomous AI marketing and sales department for automotive businesses.**
> Not an AI social media tool. The difference is the whole product.

---

## What this is

DealerAI OS runs the full commercial loop for a car dealer or exporter:

```
Inventory → Market Research → Strategy → Content → Creative → Publishing
    → Engagement → Leads → Sales → Ads → Analytics → Learning → next cycle
```

A **Growth Director** orchestrator decomposes business goals into work for specialist
agents. Every tenant gets its own brain: brand identity, inventory, customers, content
history, and a playbook that improves with use.

---

## Reading order

| # | Document | Read it for |
|---|----------|-------------|
| 00 | [PRD](00-prd.md) | What we're building, for whom, why it wins, what we refuse to build |
| 01 | [System Architecture](01-system-architecture.md) | Components, runtime topology, connectors, model gateway, media pipeline |
| 02 | [Agent Architecture](02-agent-architecture.md) | Agent contract, orchestrator loop, tools, guardrails, autonomy modes, registry |
| 03 | [Database Schema](03-database-schema.md) | Tenancy model, RLS, table design decisions |
| 04 | [Memory Architecture](04-memory-architecture.md) | The eight brains, what is RAG vs. what is a SQL join, the learning loop |
| 05 | [Workflows](05-workflows.md) | Event catalog + every end-to-end flow with failure handling |
| 06 | [MVP Scope](06-mvp-scope.md) | Phase 1 in/out, acceptance criteria, deliberate deferrals |
| 07 | [API Design](07-api-design.md) | Routes, auth, SSE, webhooks, errors, idempotency |
| 08 | [Folder Structure](08-folder-structure.md) | Monorepo layout, what lives where |
| 09 | [Implementation Plan](09-implementation-plan.md) | Milestones → tasks → acceptance tests. Build from this. |

Runnable schema: [`supabase/migrations/0001_init.sql`](../supabase/migrations/0001_init.sql) (MVP)
and [`0002_growth.sql`](../supabase/migrations/0002_growth.sql) (ads + market intelligence).
**The SQL is the source of truth for the data model.** Doc 03 explains it; it does not
duplicate it.

---

## Locked decisions

These are settled. Changing one invalidates several documents — say so explicitly if you do.

| Decision | Choice | Why |
|---|---|---|
| Agent runtime | **Python 3.12 + FastAPI** service | Long-running jobs, best AI/vision/eval ecosystem, clean worker story |
| UI | **Next.js 16 (App Router) + TypeScript** | Dashboard-heavy product; Next is the right tool. Scaffolds at 16.3.4 — note the middleware file convention is deprecated, so the auth gate is `proxy.ts`. |
| Datastore | **Supabase** — Postgres 17 + pgvector + Auth + Storage | RLS on `tenant_id` from line one; auth and storage solved |
| Tenant isolation | **Row Level Security, always on, no exceptions** | Tenant leakage is the one bug that kills the company |
| Model provider | **Google Gemini** (`google-genai`) | Single provider. `ai.gateway.complete()` is the only seam, so swapping again is 2 files. |
| Reasoning model | `gemini-3.8-flash` | Orchestrator, strategy, ads decisions. **GA only** - `gemini-3-pro-preview` was shut down while still the newest Pro; `gemini-2.5-pro` is refused to new keys and no 3.x Pro is GA. |
| Workhorse model | `gemini-2.5-flash` | Copy, analysis, sales replies |
| Cheap model | `gemini-2.5-flash-lite` | Intent classification, spam, routing. Thinking disabled. |
| Job system | **Postgres `events` outbox + Python worker** (`SKIP LOCKED`) | Redis deferred until throughput demands it — see 01 |
| Creative rendering | **Deterministic compositor, not text-to-image** | Generative models hallucinate badges, grilles, and proportions. Dealers sell *this* car. See 01. |
| Doc language | English | Product surfaces are trilingual (AR/EN/FR); engineering docs are not |

**Tenant zero:** Pollux Motors (UAE dealer/exporter, trilingual catalog) is the design
partner. Every MVP feature must be usable by them in week one, or it is not MVP.

---

## Local development

```bash
cp .env.example .env
npm run db:up        # Postgres 17 + pgvector on :54332
npm run db:migrate
npm run check        # lint + typecheck + tests
npm run api          # http://localhost:8000/internal/health
```

Requires Docker, Node 22+, and [uv](https://docs.astral.sh/uv/). Python 3.12 is pinned in
`apps/api/.python-version`; uv fetches it.

Three things about the local setup that are not obvious:

- **Port 54332, not 54322.** The Supabase CLI default is often already taken by another
  project's stack on the same machine. If `db:up` says the port is "forbidden", Windows has
  reserved the range that holds it (`netsh interface ipv4 show excludedportrange protocol=tcp`):
  set `DB_PORT=55432` in `.env` and use that port in its two database URLs.
- **Postgres 17 locally, matching the Supabase project.** Testing on a different major
  version than production is how you find out about a behaviour change at the worst
  possible moment.
- **`0000_local_shim.sql` runs only when `ENV=local`.** It creates `auth.users`,
  `auth.uid()`, and the `anon` / `authenticated` / `service_role` roles that Supabase
  provides for real. The migrate script skips it in every other environment.
- **npm scripts, not a Makefile.** `make` is not present on a stock Windows box, and the
  repo already needs Node and uv. Adding a third task runner to save typing is not worth
  an install step.

## Deploying the schema to Supabase

Environment variables override `.env`, and the migrate script skips
`0000_local_shim.sql` whenever `ENV` is not `local`, so deploying is one command
with two overrides:

```bash
cp .env.staging.example .env.staging   # fill in the pooler DSN, then:
npm run db:migrate:staging
```

`.env.staging` is gitignored. The credential lives in a file, never in a shell
command, a chat message, or a commit — anywhere it lands in a scrollback is
somewhere it can be read later. If one has been exposed, rotate it in
**Settings → Database → Reset database password** before doing anything else.

Note there is no `DATABASE_URL` in `.env.staging`, only
`MIGRATION_DATABASE_URL`. Only the migration runner should reach staging from a
laptop; the application connects as `dealerai_app` from its own deployment with
its own secret.

Then the one ops step per environment, which is the only thing not in version
control because it carries a secret:

```sql
alter role dealerai_app login password '<from your secret manager>';
```

Deliberately **not** using `supabase db push`: the CLI expects timestamped
migration filenames, and our own runner already tracks applied migrations with
checksums and refuses to re-run an edited one. Two migration systems over one
directory is how a schema drifts.

**Never point `DATABASE_URL` or `MIGRATION_DATABASE_URL` in `.env` at a real
project.** The test suite issues `delete from tenants`, which cascades to every
row a dealership owns. `tests/conftest.py` refuses to run unless both DSNs are
localhost, but the discipline is the real protection.

## Status

| Area | State |
|---|---|
| Documentation | Complete — this set |
| Schema | Applied locally, and from empty on every CI run. **The Supabase project it was first applied to (`fqajkmjrwbthmpendojj`, Tokyo) no longer exists** — found in October 2026: its address does not resolve. It goes onto a new project on the staging day ([sales/10-staging.md](sales/10-staging.md) §2). As it stood there: RLS forced on all 35 tenant tables, all 3 views `security_invoker`, security linter clean except one documented warning. |
| **M0 Foundation** | **complete** — T0.1–T0.8 |
| **M1 Tenancy** | **complete** — T1.1–T1.5. Shell, auth gate, RTL, workspace switcher, approvals queue. |
| Known gap | **A real sign-in has never been exercised.** Supabase email confirmation is ON and the built-in SMTP rate-limits immediately, so no test user could be created. The gate, redirect and session plumbing are verified; the credential round trip is not. Confirm a user (or disable confirmation on the dev project) and log in once. **Still true.** What it needed from the code is done (Sales S7 Part D): sessions verified against the keys a project publishes, email links that open in any browser, a forgotten password, an image, and a check that a deployment is fit. The sign-in itself is the staging day's ([sales/10-staging.md](sales/10-staging.md) §7). |
| M3 Content factory | T3.2–T3.8 done — one vehicle in, eight guarded bilingual pieces out, reviewed on the Content screen: edited, approved or rejected with a reason, the run watched live; approved pieces put on a week or month calendar held to the dealer's posting limit and quiet hours. Generation runs live again on `gemini-3.8-flash`, with Gemini 3's thought signatures sent back ([09](09-implementation-plan.md) § T3.7): a full week planned and written, 6 of 6 content evals passing live; a call to action can only be one the dealer approved, in each language. **T3.1 done** — the brand read from the dealer's own logo, posts and captions (colours counted from the pixels, calls to action quoted from the captions) into a draft only a person can confirm. **M3 complete** |
| M4 Publishing | T4.3 done — a scheduled piece goes out to every connected Instagram and Facebook account within a minute of its slot, each account its own row: a car sold or repriced since stops it, a refusal is told with its cause, a passing failure is tried three times, and its numbers are booked. On the mock connector until the Meta app review allows T4.1/T4.2 |
| **Lifecycle** | Purchase to sale, mapped in [`docs/lifecycle/`](lifecycle/README.md). **L1 done** — acquisition, cost ledger in any currency, landed cost and margin, an AI that reads purchase invoices, inventory screens. **L2 done** — recommended price and floor, a morning re-price sweep through approvals, stale content flagged on every price change. **L3 done** — reconditioning inside a budget: work over it waits for an owner's approval before the money is spent, inspection photos read into priced work. **L4 done** — where a bought car is and what it is still missing, papers and fees, told the day it arrives; shipping documents read and matched to the car by VIN. What Pollux's own site says, and what it changed, is in [`docs/lifecycle/pollux.md`](lifecycle/pollux.md). **L6 done** — orders priced on an invoice that separates price, fees, freight and duties, paid in three stages; a price under the floor waits for an owner; a deposit reserves the car and stops its marketing; transfer receipts read into payments. **L7 done** — the export file by Pollux's own procedure per destination, each step's paper kept, the bill of lading draft checked against the order, the commercial invoice drafted from the record and signed. **L8 done** — what the month made and what each car costs to keep, on the dashboard and in the owner's morning brief; a check-in booked for the salesperson when a car is sold; a past buyer seen before the reply. **L5 done** — a buying list of the cars customers asked for in the last 30 days that the dealer does not have, read from their own words in Arabic, English or French, each with what the dealer's own sales say it is worth and the most to pay; one car appraised the same way, a trade-in's photos read into priced repairs. Every slice of the plan is built |
| M2 Inventory | API side complete — T2.1 CRUD, T2.3 photo QA, T2.4 CSV import, T2.5 enrichment, T2.6 stock report · T2.2 upload needs a Storage bucket · inventory screens need a working sign-in |
| Tests | 1,903 backend tests passing, 8 skipped (2026-11-28); the guards and the number reader at 100% of branches, in CI; 431 web tests; 66 end-to-end, in a browser (`npm run e2e`) · live evals green (`npm run eval:gateway`, `npm run eval:vision` — deselected by default, they spend money) |
| Supabase | **Staging was deployed** (2026-10-06): its project in Singapore on the Free plan, and the API, the worker and the web app on Render's free plan. **On 2026-11-28 it was down** — its project no longer answers, most likely paused for a week without activity — and it still ran `sales/phase-1` at migration 0015. Render now deploys `main`; a deployment refuses to start on a database missing a migration, and stores media in a private bucket with the project's secret key. [sales/10-staging.md](sales/10-staging.md) has staging's way back, then the path to the pilot (§9). |
| Production readiness | Code side done 2026-11-28 (§9 of the staging page): deploy checks, private media, the schema check, security headers, production dependencies auditing clean. Left: accounts, money and Meta — the owner's, in §9's order |
| Meta / WhatsApp / TikTok app review | Not started — **long lead time, start now** |

---

## Glossary

- **Tenant** — one dealership or exporter workspace. `tenant_id` is on every row.
- **Company Brain** — the union of a tenant's brand, inventory, customer, content, and learning memory.
- **Playbook** — a tenant's versioned, human-readable file of learned rules. The output of the learning loop.
- **Agent run** — one orchestrated unit of work, with a DAG of tasks, a trace, and a cost.
- **Autonomy mode** — Copilot / Assisted / Autopilot. Controls what an agent may do without a human.
- **Connector** — an adapter that hides one external platform's API behind our capability interface.
