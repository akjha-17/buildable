import pytest


@pytest.fixture(autouse=True)
def _no_model_armor(monkeypatch: pytest.MonkeyPatch):
    """Tests never call Model Armor; the ones about screening replace it with a fake (tests/test_model_armor.py)."""
    monkeypatch.setenv("MODEL_ARMOR", "off")
