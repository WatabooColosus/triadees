"""Regression for explicit shared inference in the canonical Runner."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from triade.core.runner import TriadeRunner


def test_injected_provider_is_shared_without_factory_or_hardware_probe(tmp_path):
    provider = SimpleNamespace(provider="fixture-native")
    with (
        patch("triade.core.runner.create_model_client") as factory,
        patch("triade.core.runner.HardwareProfiler") as profiler,
    ):
        runner = TriadeRunner(
            runs_dir=tmp_path / "runs",
            db_path=tmp_path / "runner.sqlite3",
            config_path=tmp_path / "missing.yml",
            use_ollama=False,
            injected_model_client=provider,
            shared_model="fixture-model",
        )
        try:
            assert runner.model_client is provider
            assert runner.central.model_client is provider
            assert runner.hypothalamus.model_client is provider
            assert runner.central_model == runner.hypothalamus_model == "fixture-model"
            assert runner.model_provider == "fixture-native"
            assert not runner.model_selection["enabled"]
            factory.assert_not_called()
            profiler.assert_not_called()
        finally:
            runner.constitution.close()


@pytest.mark.parametrize(
    "options",
    [
        {"use_ollama": True, "shared_model": "fixture-model"},
        {"use_ollama": False},
        {
            "use_ollama": False,
            "shared_model": "fixture-model",
            "central_model": "other-model",
        },
    ],
)
def test_injected_provider_rejects_ambiguous_configuration(tmp_path, options):
    with pytest.raises(ValueError, match="injected provider"):
        TriadeRunner(
            runs_dir=tmp_path / "runs",
            db_path=tmp_path / "runner.sqlite3",
            config_path=tmp_path / "missing.yml",
            injected_model_client=SimpleNamespace(provider="fixture-native"),
            **options,
        )
