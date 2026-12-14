# Traffic Control Architecture & Proxy Boundaries

## 1. Why Centralize LLM Traffic Governance?

Calling model vendor SDKs directly (`ChatGroq`, `OpenAI`, `Anthropic`) couples business logic to single-vendor rate limits, credential distribution, and inconsistent observability formats. Introducing an HTTP gateway control plane resolves four structural bottlenecks:

| Concern | Direct Vendor SDK Calls | Gateway-Controlled Architecture |
| --- | --- | --- |
| **Credential Management** | Raw keys copied across services and notebooks | Provider secrets vaulted behind `@slug` virtual routes |
| **Fault Tolerance** | Hand-written retry loops and custom catch blocks | Declarative JSON/dict policies executed at the proxy layer |
| **Model Portability** | Vendor SDK refactors per model swap | Change `targets` or `@slug/model` header with zero app rewrite |
| **Cost & Usage Audits** | Fragmented vendor billing dashboards | Unified request log keyed by `_user`, session, and capability |

---

## 2. Virtual Provider Slugs vs. Remotely Hosted Profiles

Portkey offers two complementary ways to target upstream providers:

1. **Inline Qualified Model References (`@provider-slug/model-id`)**:
   - Defined in [`ModelTargetCatalog`](../src/traffic_gateway/config/gateway_settings.py) via `qualify_flagship()` and `qualify_compact()`.
   - Ideal for rapid experimentation, deterministic unit tests, and version-controlled routing policies inside [`TrafficPolicyBuilder`](../src/traffic_gateway/policies/traffic_policies.py).
2. **Managed Config Profiles (`pc-...`)**:
   - Created and versioned in the gateway console, then referenced solely by ID via `PORTKEY_SAVED_PROFILE_ID`.
   - Allows platform engineers to rotate weights, add regional backups, or adjust timeout ceilings in production without touching Python source files.

---

## 3. Request Lifecycle Across Layers

```mermaid
sequenceDiagram
    participant App as Caller Service / LCEL Chain
    participant Adapter as ManagedGatewayAdapter / LangChainGatewayFactory
    participant Proxy as Portkey AI Gateway
    participant Cache as Gateway Cache Store
    participant Tier1 as Primary Provider (@primary-groq-route)
    participant Tier2 as Backup Provider (@secondary-groq-route)

    App->>Adapter: dispatch_completion(prompt, policy, telemetry_tags)
    Adapter->>Proxy: HTTPS POST + x-portkey-config + x-portkey-metadata
    Proxy->>Cache: Lookup normalized prompt hash / vector
    alt Cache Hit (and cache_force_refresh != true)
        Cache-->>Proxy: Cached completion payload
        Proxy-->>Adapter: Immediate response (0 upstream tokens)
    else Cache Miss
        Proxy->>Tier1: Forward inference request (with timeout SLA)
        alt Tier 1 succeeds
            Tier1-->>Proxy: Completion + token counts
        else Tier 1 returns 401/408/429/5xx after retries
            Proxy->>Tier2: Automatic failover invocation
            Tier2-->>Proxy: Backup completion
        end
        Proxy->>Cache: Store response (if caching enabled)
        Proxy->>Proxy: Persist _user telemetry log
        Proxy-->>Adapter: Response + metadata headers
    end
```

---

## 4. Separation of Concerns: Proxy vs. Guardrails

In production multi-agent systems (such as RAG knowledge assistants or automated customer support workflows), gateway routing sits orthogonal to semantic safety:

- **Input Safety Stage**: Validates PII boundaries, prompt injection signatures, and topical compliance before inference leaves the trust boundary.
- **Traffic Control Stage (This Project)**: Handles connection pooling, exponential retries, fallback cascades, weighted traffic distribution, and response caching.
- **Output Safety Stage**: Verifies groundedness, schema adherence, and policy compliance before delivering output to callers.
