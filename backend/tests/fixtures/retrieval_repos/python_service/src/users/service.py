"""User lookup and account operations."""


def get_user_by_id(repository, user_id: str):
    """Fetch a user record by its stable identifier."""
    return repository.find_by_id(user_id)


def create_user(repository, email: str, password_hash: str):
    """Persist a new user account."""
    return repository.insert({"email": email, "password_hash": password_hash})
