# LLM Traffic Control & Observability Gateway

Production reference implementation for routing, fault-tolerant failover, weighted traffic splitting, deterministic/semantic caching, per-tenant telemetry attribution, and OpenAI-compatible LangChain orchestration using **Portkey AI Gateway**.

Rather than embedding retries, API credentials, fallback logic, and cost instrumentation inside every microservice or notebook, this architecture centralizes traffic governance at a lightweight proxy boundary between orchestrators and upstream foundation model providers.

---

## Architectural Overview

```mermaid
flowchart LR
    Caller["Application / LCEL Pipeline<br/>(Portkey SDK or ChatOpenAI)"] -->|"x-portkey-* headers + metadata"| Proxy["Portkey AI Gateway<br/>Traffic Control Plane"]

    subgraph Policies["Gateway Policy Enforcement"]
        direction TB
        CacheCheck["Response Cache<br/>(Simple / Semantic)"]
        Resilience["Timeout SLA & Exponential Retries<br/>(408 / 429 / 5xx)"]
        Router["Strategy Engine<br/>(Failover / 70-30 Load Split)"]
        Telemetry["Token, Latency & _user Telemetry"]
    end

    Proxy --> Policies
    Router -->|"Primary Tier"| Groq70B["@primary-groq-route<br/>llama-3.3-70b-versatile"]
    Router -->|"Backup / Split Tier"| Groq8B["@secondary-groq-route<br/>llama-3.1-8b-instant"]
```

---

## Repository Layout

| Path | Responsibility |
| --- | --- |
| [`src/traffic_gateway/config/gateway_settings.py`](src/traffic_gateway/config/gateway_settings.py) | Typed credential resolution (`.env`) and immutable `ModelTargetCatalog` route qualifiers (`@slug/model`) |
| [`src/traffic_gateway/policies/traffic_policies.py`](src/traffic_gateway/policies/traffic_policies.py) | `TrafficPolicyBuilder` producing retry, timeout SLA, fallback, forced failover, 70/30 split, cache, and full mesh configs |
| [`src/traffic_gateway/clients/portkey_adapter.py`](src/traffic_gateway/clients/portkey_adapter.py) | `ManagedGatewayAdapter` wrapping direct completions, actor telemetry stamping, cache bypass, timing measurement, and streaming |
| [`src/traffic_gateway/clients/langchain_adapter.py`](src/traffic_gateway/clients/langchain_adapter.py) | `LangChainGatewayFactory` binding `ChatOpenAI(base_url=PORTKEY_GATEWAY_URL)` with `createHeaders(...)` for LCEL chains |
| [`src/traffic_gateway/suites/resilience_scenarios.py`](src/traffic_gateway/suites/resilience_scenarios.py) | `GatewayExperimentRunner` implementing 13 isolated baseline & production traffic-control scenarios |
| [`src/traffic_gateway/suites/cli_runner.py`](src/traffic_gateway/suites/cli_runner.py) | CLI entrypoint (`traffic-gateway --list` / `--scenario <key>`) |
| [`docs/01-traffic-control-architecture.md`](docs/01-traffic-control-architecture.md) | Deep dive into proxy control plane, virtual route slugs vs. saved dashboard profiles, and Gateway vs. Guardrails separation |
| [`docs/02-resilience-and-caching-policies.md`](docs/02-resilience-and-caching-policies.md) | Configuration mechanics for exponential backoff, request deadlines, active failover, weighted splits, and cache invalidation |
| [`docs/03-langchain-and-streaming-integration.md`](docs/03-langchain-and-streaming-integration.md) | Zero-rewrite LangChain/LCEL drop-in integration and SSE streaming telemetry |

---

## Capability Matrix

| Capability | Policy / Mechanism | Key Behavior |
| --- | --- | --- |
| **Virtual Key Isolation** | `@primary-groq-route/llama-3.3-70b-versatile` | Upstream provider credentials remain stored in the gateway vault rather than application code |
| **Tenant Attribution** | `metadata={"_user": ..., "correlation_id": ...}` | Tracks spend, token volume, and p95 latency per customer, workflow, and environment |
| **Transient Recovery** | `TrafficPolicyBuilder.build_retry_policy()` | Retries `429`, `500`, `502`, `503`, `504` automatically with exponential backoff |
| **Bounded Latency SLA** | `TrafficPolicyBuilder.build_timeout_retry_policy()` | Aborts stalled completions after `request_timeout` ms (`408`) and retries within budget |
| **Multi-Tier Failover** | `strategy: {"mode": "fallback"}` | Automatically reroutes HTTP errors (including `401` key failures or rate exhaustion) to secondary tier |
| **Weighted Routing** | `strategy: {"mode": "loadbalance"}` | Splits live requests stochastically (e.g., 70% flagship / 30% compact) for gradual rollouts |
| **Edge Response Cache** | `cache: {"mode": "simple" \| "semantic"}` | Eliminates duplicate token billing and supports per-call bypass via `cache_force_refresh=True` |
| **Framework Bridge** | `ChatOpenAI(base_url=PORTKEY_GATEWAY_URL)` | Integrates LCEL (`prompt \| llm \| StrOutputParser()`) transparently through HTTP headers |
| **Production Mesh** | `build_production_mesh_policy()` | Combines failover + 30s timeout + bounded retries + caching + structured metadata + streaming |

---

## Gateway Control Plane vs. Safety Guardrails

Enterprise AI platforms separate **traffic engineering** from **semantic safety enforcement** because each solves a distinct operational problem:

- **LLM Traffic Gateway (this repository)**: Manages *how requests travel*: credential vaulting, sub-10ms proxy overhead, automated retries, timeout deadlines, provider failover, response caching, and spend/latency observability.
- **Safety Guardrails (e.g., NeMo Guardrails, content moderators)**: Manages *what content passes*: PII redaction, jailbreak detection, prompt-injection defense, and domain policy enforcement before or after model inference.

Combined in production: **Input Guardrail → LLM Traffic Gateway → Upstream Provider(s) → Output Guardrail**.

---

## Quickstart

```bash
# 1. Create virtual environment and install package + dependencies
python -m venv .venv
.venv\Scripts\activate
pip install -e .

# 2. Configure credentials and route slugs
copy .env.example .env
# Populate PORTKEY_GATEWAY_TOKEN, GROQ_PROVIDER_KEY, and provider slugs

# 3. Inspect registered scenarios and run any target module
python -m traffic_gateway.suites.cli_runner --list
python -m traffic_gateway.suites.cli_runner --scenario production_mesh
```

---

## Configuration Schema Reference

1. **`GatewayCredentials` ([gateway_settings.py](src/traffic_gateway/config/gateway_settings.py))**: Loads gateway tokens and slug qualifiers cleanly without embedding keys in source files.
2. **`TrafficPolicyBuilder` ([traffic_policies.py](src/traffic_gateway/policies/traffic_policies.py))**: Generates composable dictionaries for `retry`, `request_timeout`, `strategy` (`fallback` / `loadbalance`), and `cache` (`simple` / `semantic`), which are passed directly into `ManagedGatewayAdapter` or `LangChainGatewayFactory`.
3. **Hot-Swappable Saved Profiles**: Supply `PORTKEY_SAVED_PROFILE_ID` (`pc-...`) in place of inline dictionaries when operations teams tune routing weights or backup models centrally from the Portkey control plane without redeploying application binaries.
