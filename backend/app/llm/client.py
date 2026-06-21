"""
LLM client — supports OpenAI-compatible APIs (GPT-4o-mini, Ollama).
Falls back gracefully when no API key is configured.
"""
import json
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class LLMClient:
    def __init__(self):
        self._client = None
        self._available = False
        self._model = None
        self._try_init()

    def _try_init(self):
        try:
            from config import settings
            from openai import OpenAI

            api_key = None
            base_url = settings.LLM_BASE_URL

            if base_url and "groq.com" in base_url and settings.GROQ_API_KEY:
                api_key = settings.GROQ_API_KEY
            elif base_url and "openrouter.ai" in base_url and settings.OPENROUTER_API_KEY:
                api_key = settings.OPENROUTER_API_KEY
            elif base_url and "openai.com" in base_url and settings.OPENAI_API_KEY:
                api_key = settings.OPENAI_API_KEY
            elif base_url and "localhost" in base_url:
                api_key = "ollama"
            else:
                logger.info("No LLM API key configured — running in rule-based mode.")
                return

            self._client = OpenAI(
                api_key=api_key,
                base_url=base_url,
            )
            self._model = settings.LLM_MODEL
            self._available = True
            logger.info(f"LLM client initialized: {self._model} @ {base_url}")
        except Exception as e:
            logger.warning(f"LLM client init failed: {e}. Using rule-based fallbacks.")

    @property
    def available(self) -> bool:
        return self._available

    def complete(
        self,
        system_prompt: str,
        user_message: str,
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> Optional[str]:
        """Make a completion call. Returns text or None if unavailable."""
        if not self._available or not self._client:
            return None

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.warning(f"LLM call failed: {e}")
            return None

    def complete_json(
        self,
        system_prompt: str,
        user_message: str,
        temperature: float = 0.1,
    ) -> Optional[dict]:
        """Make a completion call and parse the response as JSON."""
        text = self.complete(
            system_prompt,
            user_message,
            temperature=temperature,
        )
        if not text:
            return None
        try:
            # Handle markdown code blocks
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0].strip()
            elif "```" in text:
                text = text.split("```")[1].split("```")[0].strip()
            return json.loads(text)
        except Exception as e:
            logger.warning(f"LLM JSON parse failed: {e}. Raw: {text[:200]}")
            return None


# Singleton
llm_client = LLMClient()
