"""Pure Maker-Checker separation-of-duties validation rules."""

from backend.src.constants.enums import WorkflowStatus
from backend.src.errors.exceptions import SelfApprovalForbiddenError, ValidationError


def validate_maker_checker_decision(
    *,
    maker_user_id: int,
    checker_user_id: int,
    current_status: str,
) -> None:
    """Enforce that a Maker cannot approve/reject their own pending workflow task."""
    if current_status != WorkflowStatus.PENDING.value:
        raise ValidationError(
            f"Workflow task is already in terminal state '{current_status}'"
        )
    if maker_user_id == checker_user_id:
        raise SelfApprovalForbiddenError(
            "Maker-Checker violation: creator cannot approve or reject their own submission."
        )
