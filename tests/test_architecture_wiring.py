"""Regression tests for architecture wiring, endpoints, and bug fixes."""
import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
_BACKEND = os.path.join(_ROOT, "backend")
for p in (_ROOT, _BACKEND):
    if p not in sys.path:
        sys.path.insert(0, p)


def test_tool_tiering_matches_tools_exactly():
    """Every tool in TOOLS must appear in TIERED_NAMES with zero phantom tools."""
    from llm.tools import TOOLS
    from llm.tool_tiering import TIERED_NAMES

    tool_names = {t["name"] for t in TOOLS}
    assert tool_names - TIERED_NAMES == set()
    assert TIERED_NAMES - tool_names == set()


def test_immune_system_emotional_context_lowercase_tiers():
    """ImmuneSystem._get_emotional_context must trigger on lowercase RiskTier values."""
    from system.immune_system import ImmuneSystem
    from system.risk_classifier import RiskTier

    immune = ImmuneSystem()
    mock_endocrine = MagicMock()
    mock_endocrine.get_hormone.side_effect = lambda h: {
        "cortisol": 0.85,
        "dopamine": 0.3,
        "serotonin": 0.5,
        "adrenaline": 0.2,
    }[h]
    immune.set_endocrine_system(mock_endocrine)

    confirm, reason = immune._get_emotional_context(RiskTier.DESTRUCTIVE, "delete_file")
    assert confirm is True
    assert "Stress elevated" in reason


def test_memory_injector_not_overwritten_in_jarvis_chat():
    """jarvis_chat must preserve MemoryInjector context + PersonalityModes + dynamic prompt."""
    import llm.jarvis as jarvis_mod

    captured_prompts = []

    async def fake_stream(**kwargs):
        captured_prompts.append(kwargs.get("system_prompt", ""))
        yield {"type": "text", "content": "Hello~"}

    mock_injector = MagicMock()
    mock_injector.build_context = AsyncMock(return_value="[USER PROFILE]\n  name: TestUser")

    mock_personality = MagicMock()
    mock_personality.get_system_prompt_suffix.return_value = "[PERSONALITY: TEST]"

    old_inj = jarvis_mod._memory_injector_ref
    old_pers = jarvis_mod._personality_modes_ref
    jarvis_mod.set_memory_injector(mock_injector)
    jarvis_mod.set_personality_modes(mock_personality)
    try:
        with patch("llm.providers.stream_chat_with_tools", side_effect=fake_stream):
            import asyncio
            async def _collect():
                out = []
                async for chunk in jarvis_mod.jarvis_chat("tell me a joke", history=[], provider="ollama", model="gpt-4o"):
                    out.append(chunk)
                return out
            asyncio.run(_collect())
    finally:
        jarvis_mod.set_memory_injector(old_inj)
        jarvis_mod.set_personality_modes(old_pers)

    assert len(captured_prompts) == 1
    prompt = captured_prompts[0]
    assert "[PERSONALITY: TEST]" in prompt
    assert "[USER PROFILE]" in prompt
    assert "name: TestUser" in prompt
    assert "You are May" in prompt


def test_main_personality_instantiated_before_wiring():
    """backend/main.py must instantiate PersonalityModes before calling set_personality_modes."""
    src = open(os.path.join(_BACKEND, "main.py"), encoding="utf-8").read()
    init_idx = src.index("personality_modes = PersonalityModes()")
    wire_idx = src.index("set_personality_modes(personality_modes)")
    assert init_idx < wire_idx


def test_remote_qr_svg_returns_svg_string():
    """generate_qr_svg must return valid SVG string (no bytes/StringIO TypeError)."""
    from remote.control import RemoteControl

    rc = RemoteControl()
    svg = rc.generate_qr_svg("http://127.0.0.1:8080/remote")
    assert isinstance(svg, str)
    assert "<svg" in svg


def test_fastapi_hud_and_settings_endpoints():
    """All frontend-polled HUD endpoints and /settings must return HTTP 200."""
    import main as backend_main

    client = TestClient(backend_main.app)
    r_settings = client.get("/settings")
    assert r_settings.status_code == 200
    assert "default_model" in r_settings.json()

    r_endo = client.get("/endocrine/status")
    assert r_endo.status_code == 200
    endo_data = r_endo.json()
    assert isinstance(endo_data["hormones"], dict)
    assert all(isinstance(v, (int, float)) for v in endo_data["hormones"].values())

    r_brain = client.get("/brain/status")
    assert r_brain.status_code == 200
    assert "regions" in r_brain.json()

    r_sleep = client.get("/sleep/status")
    assert r_sleep.status_code == 200
    sleep_data = r_sleep.json()
    assert "state" in sleep_data
    assert "idle_seconds" in sleep_data
