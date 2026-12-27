"""Shared fixtures."""

from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def integration(recorder_mock, enable_custom_integrations, hass):
    """Use the integration without the real dashboard."""
    hass.config.components.update({"frontend", "http"})
    with patch("custom_components.pluviometre._async_register_card"):
        yield
