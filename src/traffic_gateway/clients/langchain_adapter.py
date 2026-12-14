"""OpenAI-compatible LangChain drop-in factory routed through the Portkey gateway endpoint."""

from typing import Any

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from portkey_ai import PORTKEY_GATEWAY_URL, createHeaders


class LangChainGatewayFactory:
    """Builds `ChatOpenAI` models and LCEL pipelines backed by Portkey gateway HTTP headers."""

    def __init__(self, gateway_token: str) -> None:
        self._gateway_token = gateway_token

    def create_langchain_llm(
        self,
        provider_slug: str,
        model_name: str,
        routing_policy: dict[str, Any] | None = None,
        telemetry_tags: dict[str, str] | None = None,
        temperature: float = 0.0,
    ) -> ChatOpenAI:
        """Instantiate an OpenAI-compatible `ChatOpenAI` instance pointed at `PORTKEY_GATEWAY_URL`."""
        gateway_headers = createHeaders(
            api_key=self._gateway_token,
            provider=provider_slug,
            config=routing_policy,
            metadata=telemetry_tags,
        )
        client_kwargs: dict[str, Any] = {
            "base_url": PORTKEY_GATEWAY_URL,
            "api_key": "managed-via-gateway",
            "model": model_name,
            "temperature": temperature,
            "default_headers": gateway_headers,
        }
        return ChatOpenAI(**client_kwargs)

    def run_direct_messages(
        self,
        provider_slug: str,
        model_name: str,
        system_instruction: str,
        user_query: str,
        telemetry_tags: dict[str, str] | None = None,
    ) -> str:
        """Execute a two-turn chat invocation through the LangChain gateway model."""
        llm = self.create_langchain_llm(
            provider_slug=provider_slug,
            model_name=model_name,
            telemetry_tags=telemetry_tags,
        )
        ai_message = llm.invoke(
            [
                ("system", system_instruction),
                ("human", user_query),
            ]
        )
        return str(ai_message.content)

    def run_lcel_pipeline(
        self,
        provider_slug: str,
        model_name: str,
        topic: str,
        routing_policy: dict[str, Any] | None = None,
        telemetry_tags: dict[str, str] | None = None,
    ) -> str:
        """Compose and invoke a `ChatPromptTemplate | ChatOpenAI | StrOutputParser` LCEL chain."""
        llm = self.create_langchain_llm(
            provider_slug=provider_slug,
            model_name=model_name,
            routing_policy=routing_policy,
            telemetry_tags=telemetry_tags,
        )
        template = ChatPromptTemplate.from_messages(
            [
                ("system", "You are a concise distributed-systems architect."),
                ("human", "Summarize key trade-offs of {topic} in two sentences."),
            ]
        )
        pipeline = template | llm | StrOutputParser()
        return str(pipeline.invoke({"topic": topic}))
