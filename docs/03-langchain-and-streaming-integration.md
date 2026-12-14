# OpenAI-Compatible LangChain & Streaming Integration

## 1. Zero-Rewrite Drop-In via `PORTKEY_GATEWAY_URL`

Existing **LangChain** and **LCEL** pipelines rarely need SDK replacement to adopt centralized traffic engineering. Instead of calling provider-specific classes directly in production paths, [`LangChainGatewayFactory`](../src/traffic_gateway/clients/langchain_adapter.py) configures standard `ChatOpenAI`:

- Sets `base_url=PORTKEY_GATEWAY_URL` so HTTP requests traverse the gateway endpoint.
- Injects `default_headers=createHeaders(...)` carrying the gateway token, provider slug, optional routing/retry/cache policy dict, and `_user` / `capability` telemetry metadata.
- Exposes standard `.invoke(...)` and composable LCEL pipelines (`ChatPromptTemplate | llm | StrOutputParser()`), preserving downstream LangChain callbacks and parsers unchanged.

---

## 2. Streaming Responses Under Full Governance

Enabling `stream=True` inside `ManagedGatewayAdapter.stream_completion()` streams Server-Sent Event (SSE) token deltas directly to callers while retaining gateway-level protections:

- **Pre-stream Fault Recovery**: Connection-time `429` or `5xx` errors trigger failover/retries *before* the first chunk reaches the client.
- **Accurate Telemetry Accounting**: Total prompt/completion token counts and end-to-end stream duration are recorded automatically against the request's `_user` and `correlation_id` tags once the stream completes.
- **Mesh Composition**: `GatewayExperimentRunner.run_streaming_route()` demonstrates streaming layered atop `build_production_mesh_policy()` (failover + 30s timeout + 2 retries + cache support).
