"""Deny-by-default authorization. Enforcement happens in the service layer, outside any model output.

Tenant scope is applied in every repository query from the authenticated principal. This module only
decides the role and ownership rules that sit on top of tenant scope.
"""

from .contracts import Principal


def can_use_skill(principal: Principal, allowed_roles: frozenset[str]) -> bool:
    return principal.role in allowed_roles


def can_read_task(principal: Principal, task_caller_id: str) -> bool:
    """Operators read every task in their tenant. Readers read only the tasks they created."""
    return principal.role == "operator" or principal.caller_id == task_caller_id


def can_cancel_task(principal: Principal, task_caller_id: str) -> bool:
    """Same rule as reads: a caller may cancel its own task, and an operator may cancel any task."""
    return can_read_task(principal, task_caller_id)
