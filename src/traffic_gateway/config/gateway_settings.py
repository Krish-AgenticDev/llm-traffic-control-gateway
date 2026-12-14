"""Environment credential loader and provider model route catalog."""

from dataclasses import dataclass
import os

from dotenv import load_dotenv


@dataclass(frozen=True)
class ModelTargetCatalog:
    """Immutable mapping of upstream provider slugs and routed model identifiers."""

    primary_slug: str = "primary-groq-route"
    secondary_slug: str = "secondary-groq-route"
    flagship_model: str = "llama-3.3-70b-versatile"
    compact_model: str = "llama-3.1-8b-instant"

    def qualify_flagship(self) -> str:
        """Return `@provider-slug/model` string for the flagship model tier."""
        return f"@{self.primary_slug}/{self.flagship_model}"

    def qualify_compact(self, use_secondary: bool = False) -> str:
        """Return `@provider-slug/model` string for the low-latency model tier."""
        chosen_slug = self.secondary_slug if use_secondary else self.primary_slug
        return f"@{chosen_slug}/{self.compact_model}"


@dataclass(frozen=True)
class GatewayCredentials:
    """Validated runtime credentials and route identifiers resolved from environment."""

    portkey_token: str
    groq_provider_key: str
    saved_profile_id: str
    targets: ModelTargetCatalog


def load_gateway_credentials(env_override: bool = False) -> GatewayCredentials:
    """Load `.env` variables and assemble a `GatewayCredentials` snapshot."""
    load_dotenv(override=env_override)

    catalog = ModelTargetCatalog(
        primary_slug=os.getenv("PORTKEY_PRIMARY_SLUG", "primary-groq-route"),
        secondary_slug=os.getenv("PORTKEY_SECONDARY_SLUG", "secondary-groq-route"),
    )

    return GatewayCredentials(
        portkey_token=os.getenv("PORTKEY_GATEWAY_TOKEN", ""),
        groq_provider_key=os.getenv("GROQ_PROVIDER_KEY", ""),
        saved_profile_id=os.getenv("PORTKEY_SAVED_PROFILE_ID", ""),
        targets=catalog,
    )
