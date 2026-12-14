"""Composable policy factory for Portkey AI Gateway routing, resilience, and caching."""

from typing import Any

from traffic_gateway.config.gateway_settings import ModelTargetCatalog


class TrafficPolicyBuilder:
    """Constructs structured Portkey gateway configuration payloads without hardcoded boilerplate."""

    DEFAULT_RETRY_STATUS_CODES: tuple[int, ...] = (429, 500, 502, 503, 504)
    TIMEOUT_RETRY_STATUS_CODES: tuple[int, ...] = (408, 429, 503)

    def __init__(self, catalog: ModelTargetCatalog | None = None) -> None:
        self._catalog = catalog or ModelTargetCatalog()

    def build_retry_policy(
        self,
        max_attempts: int = 3,
        status_codes: tuple[int, ...] | None = None,
    ) -> dict[str, Any]:
        """Return an exponential-backoff retry directive for transient upstream HTTP failures."""
        codes = list(status_codes or self.DEFAULT_RETRY_STATUS_CODES)
        return {
            "retry": {
                "attempts": max_attempts,
                "on_status_codes": codes,
            }
        }

    def build_timeout_retry_policy(
        self,
        timeout_ms: int = 10_000,
        max_attempts: int = 3,
        status_codes: tuple[int, ...] | None = None,
    ) -> dict[str, Any]:
        """Combine an SLA request timeout budget (in milliseconds) with bounded retries."""
        codes = list(status_codes or self.TIMEOUT_RETRY_STATUS_CODES)
        return {
            "request_timeout": timeout_ms,
            "retry": {
                "attempts": max_attempts,
                "on_status_codes": codes,
            },
        }

    def build_fallback_policy(
        self,
        primary_temperature: float = 0.7,
        backup_temperature: float = 0.7,
    ) -> dict[str, Any]:
        """Create an ordered failover chain from flagship tier to compact high-availability tier."""
        return {
            "strategy": dict(mode="fallback"),
            "targets": [
                {
                    "provider": self._catalog.primary_slug,
                    "override_params": {
                        "model": self._catalog.flagship_model,
                        "temperature": primary_temperature,
                    },
                },
                {
                    "provider": self._catalog.secondary_slug,
                    "override_params": {
                        "model": self._catalog.compact_model,
                        "temperature": backup_temperature,
                    },
                },
            ],
        }

    def build_forced_failover_policy(
        self,
        faulty_provider_slug: str = "groq",
        faulty_api_key: str = "invalid-token-for-failover-verification",
    ) -> dict[str, Any]:
        """Configure an intentionally invalid primary target to verify automatic secondary failover."""
        return {
            "strategy": dict(mode="fallback"),
            "targets": [
                {
                    "provider": faulty_provider_slug,
                    "api_key": faulty_api_key,
                    "override_params": {"model": self._catalog.flagship_model},
                },
                {
                    "provider": self._catalog.secondary_slug,
                    "override_params": {"model": self._catalog.compact_model},
                },
            ],
        }

    def build_weighted_split_policy(
        self,
        primary_ratio: float = 0.7,
        secondary_ratio: float = 0.3,
    ) -> dict[str, Any]:
        """Distribute incoming inference requests across heterogeneous model tiers by weight."""
        return {
            "strategy": dict(mode="loadbalance"),
            "targets": [
                {
                    "provider": self._catalog.primary_slug,
                    "weight": primary_ratio,
                    "override_params": {"model": self._catalog.flagship_model},
                },
                {
                    "provider": self._catalog.secondary_slug,
                    "weight": secondary_ratio,
                    "override_params": {"model": self._catalog.compact_model},
                },
            ],
        }

    def build_cache_policy(self, mode: str = "simple") -> dict[str, Any]:
        """Enable deterministic (`simple`) or embedding-based (`semantic`) gateway caching."""
        return {"cache": {"mode": mode}}

    def build_production_mesh_policy(
        self,
        timeout_ms: int = 30_000,
        retry_attempts: int = 2,
        cache_mode: str = "simple",
    ) -> dict[str, Any]:
        """Assemble an end-to-end production policy combining failover, SLA bounds, retries, and cache."""
        mesh_policy: dict[str, Any] = {
            **self.build_fallback_policy(),
            "request_timeout": timeout_ms,
            "retry": {
                "attempts": retry_attempts,
                "on_status_codes": list(self.DEFAULT_RETRY_STATUS_CODES),
            },
            "cache": {"mode": cache_mode},
        }
        return mesh_policy
