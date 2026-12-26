from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent

def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}

@dataclass
class Settings:
    postgres_dsn: str = "postgresql://fixflow:fixflow@localhost:5433/fixflow"
    mongo_uri: str = "mongodb://localhost:27018/"
    mongo_db: str = "fixflow"

    llm_provider: str = "mock"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"

    langsmith_tracing: bool = False
    langsmith_api_key: str | None = None
    langsmith_project: str = "fixflow-voice-agent"
    langsmith_endpoint: str | None = None

    data_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "data")
    artifacts_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "artifacts")

    @property
    def faq_path(self) -> Path:
        return self.data_dir / "faq_price_list.md"

    @property
    def scenarios_path(self) -> Path:
        return self.data_dir / "scenarios.json"

    @property
    def traces_dir(self) -> Path:
        return self.artifacts_dir / "traces"

    @property
    def use_real_llm(self) -> bool:
        return self.llm_provider.strip().lower() == "openai" and bool(self.openai_api_key)

    @classmethod
    def from_env(cls, env_file: str | os.PathLike[str] | None = None) -> "Settings":
        env_path = Path(env_file) if env_file else PROJECT_ROOT / ".env"
        if env_path.exists():
            load_dotenv(env_path, override=False)

        return cls(
            postgres_dsn=os.getenv(
                "POSTGRES_DSN", "postgresql://fixflow:fixflow@localhost:5433/fixflow"
            ),
            mongo_uri=os.getenv("MONGO_URI", "mongodb://localhost:27018/"),
            mongo_db=os.getenv("MONGO_DB", "fixflow"),
            llm_provider=os.getenv("LLM_PROVIDER", "mock"),
            openai_api_key=os.getenv("OPENAI_API_KEY") or None,
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            langsmith_tracing=_as_bool(os.getenv("LANGSMITH_TRACING") or os.getenv("LANGCHAIN_TRACING_V2")),
            langsmith_api_key=os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY") or None,
            langsmith_project=os.getenv("LANGSMITH_PROJECT") or os.getenv("LANGCHAIN_PROJECT") or "fixflow-voice-agent",
            langsmith_endpoint=os.getenv("LANGSMITH_ENDPOINT") or os.getenv("LANGCHAIN_ENDPOINT") or None,
        )

    def configure_tracing(self) -> bool:
        enabled = bool(self.langsmith_tracing and self.langsmith_api_key)
        os.environ["LANGSMITH_TRACING"] = "true" if enabled else "false"

        os.environ["LANGCHAIN_TRACING_V2"] = "true" if enabled else "false"
        if enabled:
            os.environ["LANGSMITH_API_KEY"] = self.langsmith_api_key or ""
            os.environ["LANGCHAIN_API_KEY"] = self.langsmith_api_key or ""
            os.environ["LANGSMITH_PROJECT"] = self.langsmith_project
            os.environ["LANGCHAIN_PROJECT"] = self.langsmith_project
            if self.langsmith_endpoint:
                os.environ["LANGSMITH_ENDPOINT"] = self.langsmith_endpoint
        return enabled

    def mongo_database(self):
        from pymongo import MongoClient

        client = MongoClient(self.mongo_uri, serverSelectionTimeoutMS=5000)
        return client, client[self.mongo_db]
