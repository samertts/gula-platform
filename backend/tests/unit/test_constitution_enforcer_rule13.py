"""Regression tests for the constitution enforcer's hardcoded-secret rule.

Enum members whose value mirrors their own name (``password = "password"``)
are identifiers, not credentials. Real secrets assigned to the same names must
still be reported.
"""

from __future__ import annotations

import importlib.util
import pathlib

_SPEC = importlib.util.spec_from_file_location(
    "constitution_enforcer",
    pathlib.Path(__file__).resolve().parents[3] / "scripts" / "constitution_enforcer.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_enforcer = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_enforcer)


def test_enum_members_mirroring_their_name_are_not_secrets() -> None:
    text = (
        "from enum import StrEnum\n"
        "class CredentialType(StrEnum):\n"
        '    password = "password"\n'
        '    api_key = "api_key"\n'
        '    oauth2_token = "oauth2_token"\n'
    )
    assert _enforcer._enum_identifier_lines(text) == {3, 4, 5}


def test_real_secret_assigned_to_enum_like_name_is_still_flagged() -> None:
    text = 'class CredentialType(StrEnum):\n    password = "hunter2-do-not-ship"\n'
    assert _enforcer._enum_identifier_lines(text) == set()


def test_non_enum_assignment_is_not_exempted() -> None:
    text = 'password = "password"\n'
    assert _enforcer._enum_identifier_lines(text) == set()


def test_syntax_error_is_tolerated() -> None:
    assert _enforcer._enum_identifier_lines("class Broken(:\n") == set()
