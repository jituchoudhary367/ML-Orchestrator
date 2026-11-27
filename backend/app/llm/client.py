import json
import logging
import time
import uuid
from sqlalchemy.orm import Session
from app.database.session import SessionLocal
from app.database.models.user import User
from app.services.security import decrypt_api_key

logger = logging.getLogger(__name__)


class LLMClient:
    def __init__(self, user_id: str | None = None):
        self._client = None
        self._available = False
        self._model = None
        self.last_usage: dict | None = None
        self.call_count: int = 0
        self._try_init(user_id)

    def _try_init(self, user_id: str | None):
        try:
            from openai import OpenAI
            from config import settings

            api_key = None
            base_url = settings.LLM_BASE_URL
            self._model = settings.LLM_MODEL

            # 1. Check user-provided BYOK settings first
            if user_id:
                try:
                    db: Session = SessionLocal()
                    user = db.query(User).filter(User.id == user_id).first()
                    if user and user.encrypted_llm_api_key:
                        decrypted_key = decrypt_api_key(user.encrypted_llm_api_key)
                        if decrypted_key:
                            api_key = decrypted_key
                            # Set appropriate base URL / model based on user's choice
                            if user.llm_provider == "openai":
                                base_url = "https://api.openai.com/v1"
                                self._model = user.llm_model or "gpt-4o-mini"
                            elif user.llm_provider == "groq":
                                base_url = "https://api.groq.com/openai/v1"
                                self._model = user.llm_model or "llama3-70b-8192"
                            elif user.llm_provider == "openrouter":
                                base_url = "https://openrouter.ai/api/v1"
                                self._model = user.llm_model or "moonshotai/kimi-k2.6:free"
                            elif user.llm_provider == "ollama":
                                base_url = "http://localhost:11434/v1"
                                api_key = "ollama"
                                self._model = user.llm_model or "llama3:latest"
                    db.close()
                except Exception as e:
                    logger.error(f"Error fetching user API key: {e}")

            # 2. Fallback to global settings if no user key provided
            if not api_key:
                if base_url and "groq.com" in base_url and settings.GROQ_API_KEY:
                    api_key = settings.GROQ_API_KEY
                elif base_url and "openrouter.ai" in base_url and settings.OPENROUTER_API_KEY:
                    api_key = settings.OPENROUTER_API_KEY
                elif base_url and "openai.com" in base_url and settings.OPENAI_API_KEY:
                    api_key = settings.OPENAI_API_KEY
                elif base_url and "localhost" in base_url:
                    api_key = "ollama"

            if not api_key:
                logger.info("No LLM API key configured — running in rule-based mode.")
                return

            self._client = OpenAI(
                api_key=api_key,
                base_url=base_url,
                timeout=15.0,
            )
            self._available = True
            logger.info(f"LLM client initialized: {self._model} @ {base_url} (User: {user_id or 'Global'})")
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
    ) -> str | None:
        """Make a completion call. Enforces active harness budgets/cancellation when present."""
        if not self._available or not self._client:
            return None

        from app.harness.session import LLMCallRecord, get_active_session
        from app.harness.types import HarnessError

        session = get_active_session()
        if session is not None:
            if session.context.is_cancelled():
                from app.harness.types import ExecutionCancelledError
                raise ExecutionCancelledError("Execution cancelled before LLM call.")
            session.budget.reserve_llm_call()

        t0 = time.monotonic()
        call_id = f"llm_{uuid.uuid4().hex[:12]}"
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
            duration_ms = round((time.monotonic() - t0) * 1000.0, 2)
            self.call_count += 1

            usage = getattr(response, "usage", None)
            prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0) if usage else 0
            completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0) if usage else 0
            total_tokens = int(getattr(usage, "total_tokens", 0) or (prompt_tokens + completion_tokens)) if usage else 0
            self.last_usage = {
                "model": self._model,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "duration_ms": duration_ms,
            }

            if session is not None:
                session.llm_records.append(
                    LLMCallRecord(
                        call_id=call_id,
                        model=self._model,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        duration_ms=duration_ms,
                        status="success",
                    )
                )
                session.budget.record_llm_usage(
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                )

            return response.choices[0].message.content
        except HarnessError:
            raise
        except Exception as e:
            duration_ms = round((time.monotonic() - t0) * 1000.0, 2)
            if session is not None:
                session.llm_records.append(
                    LLMCallRecord(
                        call_id=call_id,
                        model=self._model,
                        duration_ms=duration_ms,
                        status="failed",
                        error=str(e),
                    )
                )
                session.budget.record_llm_usage()
            logger.warning(f"LLM call failed: {e}")
            return None

    def complete_json(
        self,
        system_prompt: str,
        user_message: str,
        temperature: float = 0.1,
    ) -> dict | None:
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


def get_llm_client(user_id: str | None = None) -> LLMClient:
    """Factory function to get a user-scoped LLM client."""
    return LLMClient(user_id)
