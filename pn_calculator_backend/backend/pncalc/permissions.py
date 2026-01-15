from __future__ import annotations
from .models import User

def has_role(user: User, *roles: str) -> bool:
    return user.role in roles
