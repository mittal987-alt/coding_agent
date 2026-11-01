"""Route registration for the sample service."""
from src.api.profile import get_profile
from src.auth.middleware import authenticate_request


def register_routes(app, repository, settings):
    app.add_route("/profile", get_profile, repository=repository)
    app.add_middleware(authenticate_request, secret=settings.JWT_SECRET)
