"""LLM client for any OpenAI-compatible chat-completions endpoint (configured via env vars)."""
from __future__ import annotations

import re

from config import Settings
from errors import LLMError


class LLMClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._client = None

    @property
    def configured(self) -> bool:
        return bool(self.settings.llm_api_key or self.settings.llm_base_url)

    def _get_client(self):
        if self._client is not None:
            return self._client
        if not self.configured:
            raise LLMError(
                "No LLM is configured. Set LLM_API_KEY (and LLM_MODEL) in backend/.env, or set "
                "LLM_BASE_URL to a local OpenAI-compatible server such as Ollama."
            )
        try:
            from openai import OpenAI

            self._client = OpenAI(
                base_url=self.settings.llm_base_url or None,
                # local servers (Ollama, LM Studio) ignore the key but the SDK requires one
                api_key=self.settings.llm_api_key or "not-needed",
                timeout=self.settings.llm_timeout,
                max_retries=1,
            )
        except Exception as exc:
            raise LLMError(f"Could not initialise the LLM client: {exc}") from exc
        return self._client

    def generate(self, system: str, user: str, max_tokens: int | None = None) -> str:
        from openai import OpenAIError

        client = self._get_client()
        if self.settings.llm_no_think:
            user += "\n\n/no_think"  # Qwen3 soft switch: skip the reasoning phase
        try:
            response = client.chat.completions.create(
                model=self.settings.llm_model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                temperature=self.settings.llm_temperature,
                max_tokens=max_tokens or self.settings.llm_max_tokens,
            )
        except OpenAIError as exc:
            raise LLMError(f"LLM request failed ({self.settings.llm_model}): {exc}") from exc
        text = self._strip_reasoning(response.choices[0].message.content or "")
        if not text:
            raise LLMError(
                "The LLM returned no answer text. If you use a reasoning model such as Qwen3, it may have spent "
                "its whole token budget thinking: set LLM_NO_THINK=true or raise LLM_MAX_TOKENS."
            )
        return text

    @staticmethod
    def _strip_reasoning(text: str) -> str:
        """Remove <think>...</think> blocks so reasoning never reaches citation validation or the UI."""
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
        if "</think>" in text:  # chat templates that open the think block in the prompt
            text = text.split("</think>", 1)[1]
        if "<think>" in text:  # unterminated: generation was cut off mid-thought
            text = text.split("<think>", 1)[0]
        return text.strip()
