<div align="center">

# FinOpsGSEC · AI FinOps Proxy

**An OpenAI-compatible proxy that keeps every AI request under budget: it sends each call to the cheapest model that can do the job and warns, degrades or blocks before a team overspends.**

Teams call AI models from several providers and nobody knows who spends what, or whether it was worth it. This proxy answers that on every request.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql&logoColor=white) ![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black) ![OpenAI compatible](https://img.shields.io/badge/API-OpenAI_compatible-412991) ![License: MIT](https://img.shields.io/badge/license-MIT-green)

<sub><b>4th of 12</b> in the <b>AI FinOps challenge</b> of the <b>Mercedes-Benz</b> hackathon · built in two days · July 2026</sub>

<br>

![Every AI request is a financial decision: the application calls FinOpsGSEC, which picks the best provider and model](docs/images/hero.png)

</div>

---

## What it does

Point any OpenAI client at the proxy instead of the provider. Nothing else changes for the team that calls it.

| | On every request | Why it matters |
|---|---|---|
| 🧭 | **Routes** `model=auto` by task category, complexity and required capabilities | Easy prompts stop paying premium-model prices |
| 💾 | **Reuses** the answer to an equivalent prompt, even reworded or in another language: local multilingual embeddings in pgvector, and never across conversations or when an entity or number changes | The same question is not paid twice |
| 🧾 | **Records** the exact tokens and cost, per team | Answers *who* spends and *what* each call costs |
| 🚦 | **Enforces** per-team budgets: warn and degrade from 80 %, block a request that would exceed it | Overspending is stopped before the invoice, not after |
| 📈 | **Forecasts** spend and raises alerts | Answers *when* to intervene |
| 🔐 | **Keeps provider keys inside the proxy** | Teams never see or send a provider credential |

<div align="center">

![The FinOps console overview: spend, budget used, projected spend, degraded and blocked requests, and the comparison between teams](docs/images/dashboard-overview.png)

<sub>The operations console, here with its built-in sample data (`VITE_USE_MOCKS=true`).</sub>

</div>

---

## How it decides

Every `model="auto"` request goes through the same pipeline:

```mermaid
flowchart TD
  A["Team app · any OpenAI client"] -->|"POST /v1/chat/completions"| B["Auth: team key + role"]
  B --> C["Classify: category · complexity · capabilities"]
  C --> D["Route: cheapest compatible model"]
  D --> E{"Budget policy"}
  E -->|"under 80 %"| F["Semantic cache"]
  E -->|"80 – 100 %"| G["Degrade one tier"]
  G --> F
  E -->|"would exceed budget"| X["429 budget_exceeded"]
  F -->|"miss"| P["OpenRouter · Fireworks · TabbyAPI"]
  F -->|"hit"| R["Audit record: tokens · cost · savings"]
  P --> R
```

Two explicit cost-saving rules, both recorded on every audit row:

1. **Cheapest compatible tier.** Low-complexity tasks go to the cheapest model that still has the capabilities the request needs (tool calling, structured output, web search, vision). If none fits, the proxy answers `400 no_compatible_model` instead of guessing.
2. **Degrade by exactly one tier, only when it pays off.** Above 80 % of the budget, the proxy drops one tier within the same category, and only if that saves at least 25 %. Otherwise it keeps the baseline and only warns.

The full criteria and the cost/quality trade-off are [below](#cost-saving-decision-criteria).

<div align="center">

![The Requests page: every intercepted call with its team, category, tier, provider, model, cost and estimated savings](docs/images/dashboard-requests.png)

</div>

---

## Run it

You need Docker, [uv](https://docs.astral.sh/uv/), Node 20+ with pnpm, [go-task](https://taskfile.dev) (or `make`) and `jq`.

```bash
cp backend/.env.example backend/.env    # add your OpenRouter, Fireworks and TabbyAPI keys
MOCK_PROVIDERS=true go-task demo-up     # or: make demo-up · drop MOCK_PROVIDERS to call real providers
```

That one target starts Postgres, applies the migrations, seeds a week of multi-team traffic and starts the proxy (`:8000`), the console (`:5173`) and two OpenWebUI instances. With `MOCK_PROVIDERS=true`, routing, budgets, cache and audit are real; only the provider answers are simulated. The first start downloads the cache's embedding model once (about 220 MB, to `~/.cache/fastembed`); after that it runs offline.

| Open | What |
|---|---|
| http://localhost:5173 | Console. Sign in with `finops_key_admin` (or a team key below) |
| http://localhost:5173/pitch | The 5-minute product presentation, built into the app |
| http://localhost:8000/docs | OpenAPI docs of the proxy |

| Demo key | Team | Role |
|---|---|---|
| `finops_key_marketing` | equipo-marketing | consumer |
| `finops_key_producto` | equipo-producto | consumer |
| `finops_key_atencion` | equipo-atencion-cliente | consumer |
| `finops_key_admin` | admin | admin (sees everything) |

```bash
curl localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer finops_key_marketing" \
  -H "Content-Type: application/json" \
  -d '{"model": "auto", "messages": [{"role": "user", "content": "Three subject lines for a launch email"}]}'
```

`go-task verify` re-proves every acceptance criterion against the running stack, and `go-task demo-down` stops it. To try only the console, run `cd frontend && VITE_USE_MOCKS=true pnpm dev`.

---

## Cost-saving decision criteria

Pipeline: `category → complexity tier → configured provider model → capability filter → budget policy → selected provider + model`.

**Criterion 1: route each task to the cheapest *compatible* tier for its complexity.**
A request is classified into a category (`qa_internal`, `web_search`, `code_generation`, `misc`) and a complexity tier (`low`, `medium`, `high`) from prompt length, category, conversation depth and consumer. Low-complexity `misc` and `qa` tasks land on the cheapest compatible model, while high-complexity `code_generation` and `qa_internal` keep a high-quality tier. A capability filter guarantees that the chosen model can still do the job; if nothing fits, the answer is `no_compatible_model` (400).

**Criterion 2: degrade by exactly one tier, only under budget pressure *and* with material savings.**
When `current_spend / budget ≥ 0.80`, the proxy looks for the model one tier below the baseline in the same category that still meets the required capabilities, and degrades only if `estimated_savings_ratio ≥ 25 %`. It never skips more than one tier: if that model does not exist, is not compatible or saves too little, it falls back to `warn_only`. If the request itself would break the budget, it is blocked with `429 budget_exceeded`.

Concurrent requests cannot overspend together: each one reserves its estimated charge under a per-team lock, and the reservation counts as spent until the request ends. Money is compared in exact decimals, not floats.

Constants: `WARNING_THRESHOLD = 0.80`, `MIN_DEGRADATION_SAVINGS = 0.25`, `EXPENSIVE_REQUEST_THRESHOLD = $0.01`, `COST_SPIKE_MULTIPLIER = 3.0`.

**Cost/quality trade-off.** Degradation drops at most one tier and never leaves the task category or drops a required capability, so the quality loss is bounded and the task can always still be done. Every degradation stores `baseline_model`, `baseline_model_cost`, `estimated_savings` and `estimated_savings_ratio`, and the console adds them up as `total_savings`.

## Security

- **Provider keys never leave the proxy.** Teams authenticate with an internal FinOps key; provider credentials live in server config and are injected per request.
- **Scope isolation is enforced server-side.** A team key reads only its own data (`403 forbidden_scope` otherwise). Only `admin` sees every team or changes budgets.
- The admin session lives in memory or `sessionStorage`, never `localStorage`; the presentation's team key lives in memory only.
- **The demo keys are public.** Set `FINOPS_KEY_MARKETING`, `FINOPS_KEY_PRODUCTO`, `FINOPS_KEY_ATENCION` and `FINOPS_KEY_ADMIN` in `backend/.env` to replace them with your own secrets.
- **The demo listens on this machine only.** The proxy, Postgres and OpenWebUI bind to `127.0.0.1`; `PROXY_HOST=0.0.0.0` exposes the proxy, and only makes sense with your own keys.

---

## Architecture

![The proxy control plane: classification, routing policy, budget policy, semantic cache and audit between the client and OpenRouter, Fireworks and TabbyAPI](docs/images/architecture.png)

Three layers: **proxy** (interception, routing, control), **storage** (audit records and hourly aggregates) and **reporting** (console API, forecast, alerts). Providers are OpenAI-compatible endpoints declared in `backend/config/providers.yaml`; models, prices and capabilities live in `backend/config/provider_models.yaml`, so adding a provider is configuration, not code.

```
.
├── backend/              FastAPI proxy + Postgres (see backend/README.md)
├── frontend/             React console and the built-in presentation (see frontend/README.md)
├── scripts/verify.sh     end-to-end acceptance smoke test
├── docs/                 demo guide, proxy flow diagram and screenshots
├── slides/               the 5-minute deck for the hackathon jury (Spanish)
├── Taskfile.yml          demo orchestration (Makefile = same commands without go-task)
└── docker-compose.yml    local Postgres with pgvector
```

## Documentation

| Document | What it covers |
|---|---|
| [docs/DEMO.md](docs/DEMO.md) | The live demo step by step, the presentation, the OpenWebUI setup and the pre-demo checklist |
| [VERIFICATION.md](VERIFICATION.md) | Each acceptance criterion with its evidence |
| [API_CONTRACT.md](API_CONTRACT.md) | The contract between backend and console |
| [BACKEND_CONTEXT.md](BACKEND_CONTEXT.md) · [FRONTEND_CONTEXT.md](FRONTEND_CONTEXT.md) | The functional specs of each side, written before the code (Spanish); the code cites their sections |
| [docs/proceso.md](docs/proceso.md) | How we worked |

## How we built it

Three people with AI coding agents that wrote much of the code from written specs. What makes the result checkable:

- **Specs and acceptance criteria first.** The API contract and a functional spec for each side came before any code ([`API_CONTRACT.md`](API_CONTRACT.md), [`BACKEND_CONTEXT.md`](BACKEND_CONTEXT.md)). The code cites the section it implements, and the backend follows the spec's test-first order (§17).
- **Acceptance tests as the judge.** [`scripts/verify.sh`](scripts/verify.sh) checks every acceptance criterion of the challenge against the running stack, and [`VERIFICATION.md`](VERIFICATION.md) records the evidence from a clean-container run. Business rules are tested against a real Postgres, not a mock.
- **A reproducible demo.** `MOCK_PROVIDERS=true` only simulates the provider answers; routing, budgets, cache and audit stay real, so the demo and `verify.sh` do not depend on external providers.

More in [docs/proceso.md](docs/proceso.md).

## Team

Built as a team for the AI FinOps challenge of the Mercedes-Benz hackathon:

- **Juan Diego Bermúdez** ([juandiego-bmu](https://github.com/juandiego-bmu))
- **Brian Polo** ([plc50](https://github.com/plc50))
- **Roberto Sánchez** ([r0zh](https://github.com/r0zh))

This repository publishes the final result of the hackathon. Everything in it was built during the event (1–2 July 2026) except the `/pitch` presentation with live demos and the small changes it needed in the console and in `/health`, added in August, and the move of the semantic cache from hashed word features to a multilingual embedding model, with the conversation in the key and an entity guard, in November. The development history (commits, specs in progress and the AI-agent workflow) lives in the team's private repository; how we worked is in [docs/proceso.md](docs/proceso.md).

## License

Released under the [MIT License](LICENSE).
