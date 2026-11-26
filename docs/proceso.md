# How we worked

Three people over the two days of the hackathon, with AI coding agents writing much of the code from written specs.

- **Specs before code.** Before any code we wrote the specification: the API contract ([`API_CONTRACT.md`](../API_CONTRACT.md)) and a functional spec for each side ([`BACKEND_CONTEXT.md`](../BACKEND_CONTEXT.md), [`FRONTEND_CONTEXT.md`](../FRONTEND_CONTEXT.md)). The agents implemented from them, the code cites the section it implements, and the specs were kept in sync with each contract version (v0.2.0, v0.3.0).
- **A contract between the two halves.** Backend and console were built in parallel against the same contract. The console has a typed mock layer (`VITE_USE_MOCKS=true`) built from the contract's example payloads, so it could be built and shown without the backend.
- **Tests first.** The backend spec fixes a red-green-refactor order (§17), and the backend tests follow its steps. Business rules are tested against a real Postgres, not a mocked one.
- **Proving each acceptance criterion.** [`scripts/verify.sh`](../scripts/verify.sh) checks every acceptance criterion of the challenge against the running stack, and [`VERIFICATION.md`](../VERIFICATION.md) records the evidence.
- **A demo that cannot fail on the network.** `MOCK_PROVIDERS=true` only simulates the provider answers; routing, budgets, cache and audit stay real.

[`slides/`](../slides/) holds the deck for the jury. After the hackathon, a new presentation with live demos against the proxy was built into the console as `/pitch`.

The organisers' brief, our internal review against the scoring rubric, the talk scripts and the agent sessions were tools for the hackathon and are not part of this repository.
