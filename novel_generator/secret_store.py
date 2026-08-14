# novel_generator/secret_store.py
# -*- coding: utf-8 -*-

from __future__ import annotations

import logging
from typing import Optional


class SecretStore:
    def __init__(self, service_name: str = "AI_NovelGenerator") -> None:
        self.service_name = service_name
        self._backend = None
        try:
            import keyring  # type: ignore

            self._backend = keyring
        except ImportError:
            self._backend = None

    def is_available(self) -> bool:
        return self._backend is not None

    def set_secret(self, username: str, secret: str) -> bool:
        if not self._backend:
            return False
        try:
            self._backend.set_password(self.service_name, username, secret)
            return True
        except Exception as e:
            logging.warning("SecretStore set_secret failed: %s", e)
            return False

    def get_secret(self, username: str) -> Optional[str]:
        if not self._backend:
            return None
        try:
            return self._backend.get_password(self.service_name, username)
        except Exception as e:
            logging.warning("SecretStore get_secret failed: %s", e)
            return None
