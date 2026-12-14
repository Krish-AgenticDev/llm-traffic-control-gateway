"""End-to-end verification suite mirroring baseline vs. policy-controlled gateway traffic."""

from collections.abc import Callable
from dataclasses import dataclass

from langchain_groq import ChatGroq

from traffic_gateway.clients.langchain_adapter import LangChainGatewayFactory
from traffic_gateway.clients.portkey_adapter import ManagedGatewayAdapter
from traffic_gateway.config.gateway_settings import GatewayCredentials
from traffic_gateway.policies.traffic_policies import TrafficPolicyBuilder


@dataclass(frozen=True)
class ScenarioDescriptor:
    """Metadata describing an individual gateway capability demonstration."""

    key: str
    title: str
    executor: Callable[[], None]


class GatewayExperimentRunner:
    """Runs modular demonstrations of gateway routing, resilience, caching, and LCEL chains."""

    def __init__(self, credentials: GatewayCredentials) -> None:
        self._creds = credentials
        self._policies = TrafficPolicyBuilder(credentials.targets)
        self._gateway = ManagedGatewayAdapter(credentials.portkey_token)
        self._langchain = LangChainGatewayFactory(credentials.portkey_token)

    def available_scenarios(self) -> list[ScenarioDescriptor]:
        """Return ordered list of runnable traffic-control scenarios."""
        return [
            ScenarioDescriptor("baseline", "Unproxied Direct Groq Baseline", self.run_direct_baseline),
            ScenarioDescriptor("basic_route", "Basic Gateway Virtual-Key Routing", self.run_basic_gateway_route),
            ScenarioDescriptor("telemetry", "Per-Actor & Session Telemetry Tagging", self.run_telemetry_tagging),
            ScenarioDescriptor("retry", "Exponential Backoff Retry Policy", self.run_retry_protection),
            ScenarioDescriptor("timeout", "SLA Request Timeout & Retry Budget", self.run_timeout_budget),
            ScenarioDescriptor("failover", "Primary-to-Compact Failover Chain", self.run_primary_failover),
            ScenarioDescriptor("forced_failover", "Simulated Key Failure & Forced Failover", self.run_forced_failover),
            ScenarioDescriptor("load_split", "70/30 Weighted Traffic Split", self.run_weighted_split),
            ScenarioDescriptor("cache_bench", "Response Cache Miss/Hit & Bypass", self.run_cache_benchmark),
            ScenarioDescriptor("saved_profile", "Dashboard Saved Config Profile", self.run_saved_profile),
            ScenarioDescriptor("langchain", "OpenAI-Compatible LangChain & LCEL", self.run_langchain_dropin),
            ScenarioDescriptor("production_mesh", "Combined Production Resilience Mesh", self.run_production_mesh),
            ScenarioDescriptor("streaming", "Server-Sent Event Streaming via Gateway", self.run_streaming_route),
        ]

    def run_direct_baseline(self) -> None:
        """Send an unproxied ChatGroq call to contrast with gateway-managed calls."""
        direct_llm = ChatGroq(
            model=self._creds.targets.flagship_model,
            api_key=self._creds.groq_provider_key,
            temperature=0.0,
        )
        reply = direct_llm.invoke("Define circuit breaking in microservice gateways in one sentence.")
        print("[baseline] direct response:", reply.content)

    def run_basic_gateway_route(self) -> None:
        """Route a standard completion through the configured Portkey provider slug."""
        reply = self._gateway.dispatch_completion(
            prompt_text="Explain why API proxies decouple application code from model vendors.",
            model_ref=self._creds.targets.qualify_flagship(),
        )
        print("[basic_route] gateway response:", reply.choices[0].message.content)

    def run_telemetry_tagging(self) -> None:
        """Attach `_user`, correlation ID, capability, and deployment tier metadata."""
        reply = self._gateway.dispatch_tagged_completion(
            prompt_text="List two benefits of per-tenant token attribution.",
            model_ref=self._creds.targets.qualify_flagship(),
            actor_id="tenant-alpha-409",
            correlation_id="corr-trace-8821",
            capability_name="knowledge-synthesis",
            deployment_tier="staging",
        )
        print("[telemetry] tagged response:", reply.choices[0].message.content)

    def run_retry_protection(self) -> None:
        """Execute a request governed by an automated 429/5xx retry policy."""
        retry_policy = self._policies.build_retry_policy(max_attempts=3)
        reply = self._gateway.dispatch_completion(
            prompt_text="Why does jittered exponential backoff protect upstream inference clusters?",
            model_ref=self._creds.targets.qualify_flagship(),
            routing_policy=retry_policy,
        )
        print("[retry] protected response:", reply.choices[0].message.content)

    def run_timeout_budget(self) -> None:
        """Enforce a 10-second SLA ceiling alongside timeout-aware retries."""
        sla_policy = self._policies.build_timeout_retry_policy(timeout_ms=10_000, max_attempts=3)
        reply = self._gateway.dispatch_completion(
            prompt_text="State the purpose of request deadlines in synchronous AI pipelines.",
            model_ref=self._creds.targets.qualify_flagship(),
            routing_policy=sla_policy,
        )
        print("[timeout] SLA-bounded response:", reply.choices[0].message.content)

    def run_primary_failover(self) -> None:
        """Demonstrate ordered fallback from 70B flagship to 8B compact tier."""
        failover_policy = self._policies.build_fallback_policy()
        reply = self._gateway.dispatch_completion(
            prompt_text="Summarize active-passive failover in distributed proxies.",
            routing_policy=failover_policy,
        )
        print("[failover] routed response:", reply.choices[0].message.content)

    def run_forced_failover(self) -> None:
        """Trigger HTTP 401 on an invalid primary target and verify seamless secondary completion."""
        fault_policy = self._policies.build_forced_failover_policy()
        reply = self._gateway.dispatch_completion(
            prompt_text="Confirm secondary model activation after primary credential rejection.",
            routing_policy=fault_policy,
        )
        print("[forced_failover] recovered response:", reply.choices[0].message.content)

    def run_weighted_split(self) -> None:
        """Dispatch sample calls through a 70/30 weighted load-balancing split."""
        split_policy = self._policies.build_weighted_split_policy(primary_ratio=0.7, secondary_ratio=0.3)
        for idx in range(1, 5):
            reply = self._gateway.dispatch_completion(
                prompt_text=f"Sample dispatch #{idx}: describe deterministic load balancing concisely.",
                routing_policy=split_policy,
            )
            print(f"[load_split #{idx}] model={reply.model} | content={reply.choices[0].message.content}")

    def run_cache_benchmark(self) -> None:
        """Compare cache miss, cache hit, and `cache_force_refresh` bypass timings."""
        cache_policy = self._policies.build_cache_policy(mode="simple")
        benchmark_prompt = "Define deterministic key-value response caching in thirty words."

        _, miss_ms = self._gateway.measure_roundtrip_ms(
            prompt_text=benchmark_prompt,
            model_ref=self._creds.targets.qualify_flagship(),
            routing_policy=cache_policy,
        )
        _, hit_ms = self._gateway.measure_roundtrip_ms(
            prompt_text=benchmark_prompt,
            model_ref=self._creds.targets.qualify_flagship(),
            routing_policy=cache_policy,
        )
        _, bypassed_ms = self._gateway.measure_roundtrip_ms(
            prompt_text=benchmark_prompt,
            model_ref=self._creds.targets.qualify_flagship(),
            routing_policy=cache_policy,
            bypass_cache=True,
        )
        print(
            f"[cache_bench] miss={miss_ms:.1f}ms | hit={hit_ms:.1f}ms | force_refresh={bypassed_ms:.1f}ms"
        )

    def run_saved_profile(self) -> None:
        """Invoke an externally managed gateway configuration via its dashboard config ID."""
        if not self._creds.saved_profile_id:
            print("[saved_profile] skipped: PORTKEY_SAVED_PROFILE_ID is not configured.")
            return
        reply = self._gateway.dispatch_completion(
            prompt_text="Verify routing via remotely hosted gateway profile.",
            routing_policy=self._creds.saved_profile_id,
        )
        print("[saved_profile] response:", reply.choices[0].message.content)

    def run_langchain_dropin(self) -> None:
        """Execute both a direct message list and an LCEL pipeline through `PORTKEY_GATEWAY_URL`."""
        direct_out = self._langchain.run_direct_messages(
            provider_slug=self._creds.targets.primary_slug,
            model_name=self._creds.targets.flagship_model,
            system_instruction="Respond accurately in one crisp sentence.",
            user_query="How does an OpenAI-compatible gateway header avoid SDK rewrites?",
            telemetry_tags={"_user": "sdk-bridge-user", "capability": "lcel-direct"},
        )
        print("[langchain:direct]", direct_out)

        lcel_out = self._langchain.run_lcel_pipeline(
            provider_slug=self._creds.targets.primary_slug,
            model_name=self._creds.targets.flagship_model,
            topic="adaptive token bucket rate limiting",
            routing_policy=self._policies.build_retry_policy(),
            telemetry_tags={"_user": "sdk-bridge-user", "capability": "lcel-chain"},
        )
        print("[langchain:lcel]", lcel_out)

    def run_production_mesh(self) -> None:
        """Execute a call guarded by fallback, 30s timeout, retries, caching, and metadata."""
        mesh_policy = self._policies.build_production_mesh_policy()
        reply = self._gateway.dispatch_completion(
            prompt_text="Summarize defense-in-depth telemetry for multi-model AI services.",
            routing_policy=mesh_policy,
            telemetry_tags={
                "_user": "enterprise-caller-01",
                "correlation_id": "mesh-exec-904",
                "capability": "production-mesh",
            },
        )
        print("[production_mesh] response:", reply.choices[0].message.content)

    def run_streaming_route(self) -> None:
        """Stream token chunks through a fallback-capable gateway policy."""
        mesh_policy = self._policies.build_production_mesh_policy()
        print("[streaming] chunks: ", end="", flush=True)
        for chunk in self._gateway.stream_completion(
            prompt_text="Write three bullet points on streaming observability in LLM gateways.",
            routing_policy=mesh_policy,
            telemetry_tags={"_user": "stream-observer", "capability": "sse-stream"},
        ):
            print(chunk, end="", flush=True)
        print()

    def run_selected(self, scenario_key: str) -> None:
        """Dispatch either a single named scenario or `all` scenarios sequentially."""
        registry = {item.key: item for item in self.available_scenarios()}
        if scenario_key == "all":
            for item in self.available_scenarios():
                print(f"\n=== Running scenario: {item.title} ({item.key}) ===")
                item.executor()
            return

        if scenario_key not in registry:
            valid_keys = ", ".join(["all", *registry.keys()])
            raise ValueError(f"Unknown scenario '{scenario_key}'. Expected one of: {valid_keys}")

        chosen = registry[scenario_key]
        print(f"\n=== Running scenario: {chosen.title} ({chosen.key}) ===")
        chosen.executor()
