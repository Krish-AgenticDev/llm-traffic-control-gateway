# Resilience, Traffic Splitting, and Caching Policies

All traffic policies in this repository are constructed declaratively by [`TrafficPolicyBuilder`](../src/traffic_gateway/policies/traffic_policies.py) so client code never embeds raw JSON blobs repeatedly.

---

## 1. Bounded Retries & Timeout Deadlines

| Policy Method | Target Failure Modes | Behavior |
| --- | --- | --- |
| `build_retry_policy()` | `429`, `500`, `502`, `503`, `504` | Executes up to `attempts` retries with exponential backoff + jitter |
| `build_timeout_retry_policy()` | Slow upstream generations (`408`) + rate limits | Aborts stalled requests after `request_timeout` milliseconds (e.g., `10_000` ms) and triggers clean retry |

> Note: `request_timeout` is always expressed in **milliseconds**, not seconds.

---

## 2. Active Failover & Forced Fault Verification

When the primary flagship model (`llama-3.3-70b-versatile`) experiences regional throttling, quota exhaustion, or authentication failures, `strategy: {"mode": "fallback"}` cascades sequentially down the `targets` array to the compact model (`llama-3.1-8b-instant`).

- **`build_fallback_policy()`**: Production active-passive hierarchy across two provider slugs.
- **`build_forced_failover_policy()`**: Injects an invalid credential on target #0 to verify deterministically (via HTTP `401` rejection) that target #1 intercepts and serves the response without surfacing an exception to the caller.

---

## 3. Weighted Traffic Splitting (`loadbalance`)

`build_weighted_split_policy(primary_ratio=0.7, secondary_ratio=0.3)` configures stochastic weighted distribution across heterogeneous model capacities:

- **Cost Optimization**: Offload 30% of routine summarization queries to compact high-throughput models while reserving flagship reasoning for 70% of requests.
- **Canary Rollouts**: Shift 5–10% of live traffic onto a newly evaluated provider or fine-tuned checkpoint while monitoring latency and token spend under `_user` / `deployment_tier` tags.

---

## 4. Edge Caching & Per-Request Invalidation

`build_cache_policy(mode="simple" | "semantic")` enables gateway-side completion reuse:

1. **`simple` mode**: Matches exact normalized request parameters (messages, model, temperature). Ideal for deterministic classification, system prompts, and repeated QA.
2. **`semantic` mode**: Uses embedding similarity to match paraphrased user intents that share the same factual answer.
3. **Cache Bypass (`bypass_cache=True` -> `cache_force_refresh=True`)**: Forces fresh generation from the upstream model while overwriting stale cached entries—demonstrated in `GatewayExperimentRunner.run_cache_benchmark()`.
