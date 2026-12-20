import custom_components.family_chore_tracker  # noqa: F401  (makes the custom integration importable)
import pytest

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield

