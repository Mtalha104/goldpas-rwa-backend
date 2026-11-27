"""Custom domain exceptions for GoldPAS RWA backend."""

from typing import Any, Optional


class AppError(Exception):
    """Base domain exception."""

    status_code: int = 400
    error_code: str = "APP_ERROR"

    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        error_code: Optional[str] = None,
        details: Optional[Any] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code
        self.details = details


class ValidationError(AppError):
    status_code = 422
    error_code = "VALIDATION_ERROR"


class AuthenticationError(AppError):
    status_code = 401
    error_code = "AUTHENTICATION_ERROR"


class AuthorizationError(AppError):
    status_code = 403
    error_code = "AUTHORIZATION_ERROR"


class SelfApprovalForbiddenError(AuthorizationError):
    error_code = "SELF_APPROVAL_FORBIDDEN"


class ComplianceBlockedError(AuthorizationError):
    error_code = "COMPLIANCE_BLOCKED"


class NotFoundError(AppError):
    status_code = 404
    error_code = "NOT_FOUND"


class ConflictError(AppError):
    status_code = 409
    error_code = "CONFLICT"


class InsufficientReserveError(ValidationError):
    error_code = "INSUFFICIENT_VAULT_RESERVE"


class BlockchainGatewayError(AppError):
    status_code = 502
    error_code = "BLOCKCHAIN_GATEWAY_ERROR"
