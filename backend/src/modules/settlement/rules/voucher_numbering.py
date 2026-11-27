"""Pure helper for generating PKR settlement voucher numbers."""

from datetime import datetime, timezone
import uuid


def generate_voucher_number(prefix: str = "GPAS-RED") -> str:
    """Generate a unique settlement voucher number."""
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    rand_part = uuid.uuid4().hex[:6].upper()
    return f"{prefix}-{date_part}-{rand_part}"
