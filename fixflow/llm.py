from __future__ import annotations

from typing import Any, Callable

from langchain_core.prompts import ChatPromptTemplate

from .config import Settings

def build_chat_model(settings: Settings):
    if not settings.use_real_llm:
        return None
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=settings.openai_model,
        temperature=0,
        api_key=settings.openai_api_key,
        timeout=30,
        max_retries=1,
    )

class StructuredChain:

    def __init__(
        self,
        *,
        name: str,
        prompt: ChatPromptTemplate,
        schema: type,
        mock_fn: Callable[[dict[str, Any]], Any],
        settings: Settings,
        model=None,
    ):
        self.name = name
        self.prompt = prompt
        self.schema = schema
        self.mock_fn = mock_fn
        self.model = model
        self.settings = settings

    def invoke(self, prompt_vars: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
        prompt_value = self.prompt.invoke(prompt_vars)
        prompt_text = prompt_value.to_string()
        meta: dict[str, Any] = {
            "provider": "deterministic-mock",
            "model": None,
            "prompt": prompt_text,
            "fallback_used": False,
            "error": None,
        }
        if self.model is not None:
            try:
                chain = self.prompt | self.model.with_structured_output(self.schema)
                result = chain.invoke(prompt_vars)
                if isinstance(result, dict):
                    result = self.schema.model_validate(result)
                meta["provider"] = "langchain-openai"
                meta["model"] = self.settings.openai_model
                return result, meta
            except Exception as exc:
                meta["provider"] = "deterministic-mock (llm fallback)"
                meta["fallback_used"] = True
                meta["error"] = f"{type(exc).__name__}: {exc}"
        result = self.mock_fn(prompt_vars)
        if isinstance(result, dict):
            result = self.schema.model_validate(result)
        return result, meta
