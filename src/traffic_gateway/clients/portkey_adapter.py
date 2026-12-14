"""Managed Portkey SDK adapter supporting policy injection, telemetry tags, caching, and streaming."""

from collections.abc import Iterator
import time
from typing import Any

from portkey_ai import Portkey


class ManagedGatewayAdapter:
    """Thin ergonomic facade over `Portkey` for policy-driven inference calls."""

    def __init__(self, gateway_token: str) -> None:
        self._base_client = Portkey(api_key=gateway_token)

    def _resolve_client(
        self,
        routing_policy: dict[str, Any] | str | None = None,
        telemetry_tags: dict[str, str] | None = None,
        bypass_cache: bool = False,
    ) -> Portkey:
        option_kwargs: dict[str, Any] = {}
        if routing_policy is not None:
            option_kwargs["config"] = routing_policy
        if telemetry_tags:
            option_kwargs["metadata"] = telemetry_tags
        if bypass_cache:
            option_kwargs["cache_force_refresh"] = True

        if not option_kwargs:
            return self._base_client
        return self._base_client.with_options(**option_kwargs)

    @staticmethod
    def build_messages(prompt_text: str, system_prompt: str | None = None) -> list[dict[str, str]]:
        """Format prompt strings into standard chat-completion message payloads."""
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt_text})
        return messages

    def dispatch_completion(
        self,
        prompt_text: str,
        model_ref: str | None = None,
        routing_policy: dict[str, Any] | str | None = None,
        telemetry_tags: dict[str, str] | None = None,
        bypass_cache: bool = False,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> Any:
        """Execute a single chat completion through the gateway with optional routing policy."""
        client = self._resolve_client(
            routing_policy=routing_policy,
            telemetry_tags=telemetry_tags,
            bypass_cache=bypass_cache,
        )
        payload: dict[str, Any] = {"messages": self.build_messages(prompt_text)}
        if model_ref is not None:
            payload["model"] = model_ref
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if temperature is not None:
            payload["temperature"] = temperature

        return client.chat.completions.create(**payload)

    def dispatch_tagged_completion(
        self,
        prompt_text: str,
        model_ref: str,
        actor_id: str,
        correlation_id: str,
        capability_name: str,
        deployment_tier: str = "production",
    ) -> Any:
        """Send an inference call stamped with structured analytics metadata (`_user`, correlation, tier)."""
        tags = {
            "_user": actor_id,
            "correlation_id": correlation_id,
            "capability": capability_name,
            "deployment_tier": deployment_tier,
        }
        return self.dispatch_completion(
            prompt_text=prompt_text,
            model_ref=model_ref,
            telemetry_tags=tags,
        )

    def measure_roundtrip_ms(
        self,
        prompt_text: str,
        model_ref: str,
        routing_policy: dict[str, Any] | None = None,
        bypass_cache: bool = False,
    ) -> tuple[Any, float]:
        """Run a completion and return `(raw_response, elapsed_milliseconds)`."""
        started = time.perf_counter()
        response = self.dispatch_completion(
            prompt_text=prompt_text,
            model_ref=model_ref,
            routing_policy=routing_policy,
            bypass_cache=bypass_cache,
        )
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        return response, elapsed_ms

    def stream_completion(
        self,
        prompt_text: str,
        routing_policy: dict[str, Any] | str,
        telemetry_tags: dict[str, str] | None = None,
    ) -> Iterator[str]:
        """Yield incremental text deltas from a streaming gateway completion."""
        client = self._resolve_client(
            routing_policy=routing_policy,
            telemetry_tags=telemetry_tags,
        )
        sse_iterator = client.chat.completions.create(
            messages=self.build_messages(prompt_text),
            stream=True,
        )
        for frame in sse_iterator:
            if not frame.choices:
                continue
            token_piece = frame.choices[0].delta.content
            if token_piece:
                yield token_piece
