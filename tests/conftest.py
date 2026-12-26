from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if os.getenv("FIXFLOW_TEST_PROVIDER", "mock").lower() != "openai":
    os.environ["LLM_PROVIDER"] = "mock"
    os.environ["OPENAI_API_KEY"] = ""

from fixflow.config import Settings
from fixflow.runner import build_context

@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings.from_env()

@pytest.fixture(scope="session")
def ctx(settings: Settings):
    context = build_context(settings, configure_tracing=False)
    if not (context.store.ping() and context.mongo.ping()):
        pytest.skip("PostgreSQL/MongoDB not reachable - start them with `docker compose up -d`")
    return context
