"""Profile HTTP endpoints."""
from src.users.service import get_user_by_id


def get_profile(repository, user_id: str):
    """Return the authenticated user's profile."""
    user = get_user_by_id(repository, user_id)
    return {"id": user["id"], "email": user["email"]}
