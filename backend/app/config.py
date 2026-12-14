"""Small environment-backed application configuration."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass


GUEST_SESSION_COOKIE_NAME = "clearnotes_guest_session"
ENVIRONMENT_VARIABLE = "CLEARNOTES_ENVIRONMENT"
SUPPORTED_ENVIRONMENTS = frozenset({"development", "production"})


@dataclass(frozen=True)
class Settings:
    environment: str

    @property
    def guest_cookie_secure(self) -> bool:
        return self.environment == "production"


def get_settings(environ: Mapping[str, str] | None = None) -> Settings:
    """Load settings from a supplied mapping or the process environment."""
    source = os.environ if environ is None else environ
    environment = source.get(ENVIRONMENT_VARIABLE, "development").strip().lower()
    if environment not in SUPPORTED_ENVIRONMENTS:
        supported = ", ".join(sorted(SUPPORTED_ENVIRONMENTS))
        raise ValueError(
            f"Unsupported {ENVIRONMENT_VARIABLE} value; expected one of: {supported}."
        )
    return Settings(environment=environment)


settings = get_settings()
