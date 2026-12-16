"""Suite-wide guard: optional integrations stay off during tests.

A developer .env with a real DART key or SMTP credentials must never make
the test suite hit the network or send real email, so the variables are
cleared for every test. Tests for the integrations pass explicit fake
env dicts / mocks instead.
"""
import pytest

_INTEGRATION_VARS = ("DART_API_KEY", "SMTP_HOST", "SMTP_PORT", "SMTP_USER",
                     "SMTP_PASSWORD", "ALERT_EMAIL_TO", "SMTP_USE_TLS")


@pytest.fixture(autouse=True)
def _integrations_disabled(monkeypatch):
    for name in _INTEGRATION_VARS:
        monkeypatch.delenv(name, raising=False)
