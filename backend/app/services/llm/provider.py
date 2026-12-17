"""LLM provider abstraction with Mock, Groq, AWS Bedrock, and Gemini Flash."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import json
from typing import Any

import boto3
import httpx

from app.core.config import Settings


@dataclass(frozen=True)
class LLMResult:
    """Standardized LLM invocation response with token/cost telemetry."""

    text: str
    parsed_json: dict[str, Any] | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    provider: str = "mock"


class LLMProvider(ABC):
    """Provider-agnostic LLM interface so models can be swapped cleanly."""

    provider_name: str

    @abstractmethod
    def generate_text(self, prompt: str, system_instruction: str = "") -> LLMResult:
        """Generate plain text completion."""

    @abstractmethod
    def generate_json(self, prompt: str, system_instruction: str = "") -> LLMResult:
        """Generate a JSON-structured response."""


class MockLLMProvider(LLMProvider):
    """Zero-cost deterministic mock provider used when no external LLM key is active."""

    provider_name = "mock"

    def generate_text(self, prompt: str, system_instruction: str = "") -> LLMResult:
        return LLMResult(text="", provider=self.provider_name)

    def generate_json(self, prompt: str, system_instruction: str = "") -> LLMResult:
        return LLMResult(text="{}", parsed_json={}, provider=self.provider_name)


class GroqProvider(LLMProvider):
    """Groq OpenAI-compatible REST client via httpx."""

    provider_name = "groq"

    _INPUT_USD_PER_M = 0.59
    _OUTPUT_USD_PER_M = 0.79

    def __init__(
        self,
        api_key: str,
        model: str = "llama-3.3-70b-versatile",
        timeout_seconds: float = 20.0,
        client: httpx.Client | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("GROQ_API_KEY must be set to use GroqProvider.")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._client = client

    def _call_api(self, prompt: str, system_instruction: str, json_mode: bool) -> LLMResult:
        url = "https://api.groq.com/openai/v1/chat/completions"
        messages: list[dict[str, str]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.1,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        client = self._client or httpx.Client(timeout=self.timeout_seconds)
        close_after = self._client is None
        try:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
        finally:
            if close_after:
                client.close()

        choices = data.get("choices") or []
        text = ""
        if choices:
            text = str((choices[0].get("message") or {}).get("content") or "")

        usage = data.get("usage") or {}
        in_tokens = int(usage.get("prompt_tokens", 0))
        out_tokens = int(usage.get("completion_tokens", 0))
        cost = (in_tokens * self._INPUT_USD_PER_M + out_tokens * self._OUTPUT_USD_PER_M) / 1_000_000

        parsed_json = json.loads(text) if (json_mode and text.strip()) else None
        return LLMResult(
            text=text,
            parsed_json=parsed_json,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            estimated_cost_usd=round(cost, 6),
            provider=self.provider_name,
        )

    def generate_text(self, prompt: str, system_instruction: str = "") -> LLMResult:
        return self._call_api(prompt, system_instruction, json_mode=False)

    def generate_json(self, prompt: str, system_instruction: str = "") -> LLMResult:
        return self._call_api(prompt, system_instruction, json_mode=True)


class BedrockProvider(LLMProvider):
    """AWS Bedrock Runtime Converse provider for low-cost models (e.g. Amazon Nova Micro)."""

    provider_name = "bedrock"

    # Approximate Amazon Nova Micro pricing per 1M tokens
    _INPUT_USD_PER_M = 0.035
    _OUTPUT_USD_PER_M = 0.14

    def __init__(
        self,
        model_id: str = "amazon.nova-micro-v1:0",
        region: str = "us-east-1",
        access_key_id: str = "",
        secret_access_key: str = "",
        bedrock_client: Any | None = None,
    ) -> None:
        self.model_id = model_id
        if bedrock_client is not None:
            self.client = bedrock_client
        else:
            kwargs: dict[str, Any] = {"region_name": region}
            if access_key_id and secret_access_key:
                kwargs["aws_access_key_id"] = access_key_id
                kwargs["aws_secret_access_key"] = secret_access_key
            self.client = boto3.client("bedrock-runtime", **kwargs)

    def _converse(self, prompt: str, system_instruction: str, json_mode: bool) -> LLMResult:
        final_prompt = (
            f"{prompt}\n\nRespond with valid JSON only, no markdown fences."
            if json_mode
            else prompt
        )
        kwargs: dict[str, Any] = {
            "modelId": self.model_id,
            "messages": [{"role": "user", "content": [{"text": final_prompt}]}],
            "inferenceConfig": {"temperature": 0.1},
        }
        if system_instruction:
            kwargs["system"] = [{"text": system_instruction}]

        response = self.client.converse(**kwargs)
        content_blocks = response.get("output", {}).get("message", {}).get("content", [])
        text = "".join(str(b.get("text", "")) for b in content_blocks)

        usage = response.get("usage") or {}
        in_tokens = int(usage.get("inputTokens", 0))
        out_tokens = int(usage.get("outputTokens", 0))
        cost = (in_tokens * self._INPUT_USD_PER_M + out_tokens * self._OUTPUT_USD_PER_M) / 1_000_000

        parsed_json = None
        if json_mode and text.strip():
            cleaned = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            parsed_json = json.loads(cleaned)

        return LLMResult(
            text=text,
            parsed_json=parsed_json,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            estimated_cost_usd=round(cost, 6),
            provider=self.provider_name,
        )

    def generate_text(self, prompt: str, system_instruction: str = "") -> LLMResult:
        return self._converse(prompt, system_instruction, json_mode=False)

    def generate_json(self, prompt: str, system_instruction: str = "") -> LLMResult:
        return self._converse(prompt, system_instruction, json_mode=True)


class GeminiFlashProvider(LLMProvider):
    """Google Gemini Flash REST client via httpx."""

    provider_name = "gemini"

    _INPUT_USD_PER_M = 0.10
    _OUTPUT_USD_PER_M = 0.40

    def __init__(self, api_key: str, model: str = "gemini-2.0-flash", timeout_seconds: float = 20.0) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY must be set to use GeminiFlashProvider.")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    def _call_api(self, prompt: str, system_instruction: str, json_mode: bool) -> LLMResult:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        payload: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.1},
        }
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"

        with httpx.Client(timeout=self.timeout_seconds) as client:
            response = client.post(url, params={"key": self.api_key}, json=payload)
            response.raise_for_status()
            data = response.json()

        candidates = data.get("candidates") or []
        text = ""
        if candidates:
            parts = candidates[0].get("content", {}).get("parts") or []
            text = "".join(str(part.get("text", "")) for part in parts)

        usage = data.get("usageMetadata") or {}
        in_tokens = int(usage.get("promptTokenCount", 0))
        out_tokens = int(usage.get("candidatesTokenCount", 0))
        cost = (in_tokens * self._INPUT_USD_PER_M + out_tokens * self._OUTPUT_USD_PER_M) / 1_000_000

        parsed_json = json.loads(text) if (json_mode and text.strip()) else None
        return LLMResult(
            text=text,
            parsed_json=parsed_json,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            estimated_cost_usd=round(cost, 6),
            provider=self.provider_name,
        )

    def generate_text(self, prompt: str, system_instruction: str = "") -> LLMResult:
        return self._call_api(prompt, system_instruction, json_mode=False)

    def generate_json(self, prompt: str, system_instruction: str = "") -> LLMResult:
        return self._call_api(prompt, system_instruction, json_mode=True)


def get_llm_provider(settings: Settings) -> LLMProvider:
    """Instantiate the configured LLM provider (Groq, Bedrock, Gemini, or Mock)."""
    if settings.llm_provider == "groq" and settings.groq_api_key:
        return GroqProvider(api_key=settings.groq_api_key, model=settings.groq_model)
    if settings.llm_provider == "bedrock" and (settings.aws_access_key_id or settings.app_env == "production"):
        return BedrockProvider(
            model_id=settings.bedrock_model_id,
            region=settings.bedrock_region,
            access_key_id=settings.aws_access_key_id,
            secret_access_key=settings.aws_secret_access_key,
        )
    if settings.llm_provider == "gemini" and settings.gemini_api_key:
        return GeminiFlashProvider(api_key=settings.gemini_api_key, model=settings.gemini_model)
    return MockLLMProvider()
