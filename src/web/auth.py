from __future__ import annotations

import os

PASSWORD = os.environ.get("APP_PASSWORD", "ifn521")


def check_password(password: str) -> bool:
    return password == PASSWORD


def is_authenticated(storage: dict) -> bool:
    return storage.get("authenticated", False)


def authenticate(storage: dict, password: str) -> bool:
    if check_password(password):
        storage["authenticated"] = True
        return True
    return False
