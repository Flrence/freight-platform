"""Exercise the architecture guard on forbidden imports."""

import pytest

from scripts.check_execution import boundary_errors


@pytest.mark.parametrize("source", ["import fastapi", "from .adapters import AssignmentInputs"])
def test_domain_rejects_framework_and_adapter_imports(source: str) -> None:
    assert boundary_errors(source, "domain")


def test_application_accepts_relative_domain_import() -> None:
    assert not boundary_errors("from .domain import Trip", "application")
