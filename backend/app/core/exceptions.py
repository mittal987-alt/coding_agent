class ServiceError(Exception):
    """Base exception for service-layer failures."""


class AgentExecutionError(ServiceError):
    """An agent execution failed."""


class AuthenticationError(ServiceError):
    """Authentication failed."""


class AuthorizationError(ServiceError):
    """The requested operation is not authorized."""


class ConflictError(ServiceError):
    """A resource conflicts with the requested operation."""


class NotFoundError(ServiceError):
    """A requested service resource does not exist."""


class PermissionDeniedError(ServiceError):
    """The caller lacks permission for the requested operation."""


class ToolExecutionError(ServiceError):
    """A tool execution failed."""


class ValidationError(ServiceError):
    """A service request failed validation."""
