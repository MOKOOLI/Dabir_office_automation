"""Server-side role and permission policy for DABIR.

The UI may hide actions for convenience, but this module is the authority.
Never accept a role or permission supplied by a client.
"""
from enum import StrEnum


class Role(StrEnum):
    OWNER = "owner"
    ORG_ADMIN = "org_admin"
    RECORDS_MANAGER = "records_manager"
    DEPARTMENT_HEAD = "department_head"
    EMPLOYEE = "employee"
    AUDITOR = "auditor"


class Permission(StrEnum):
    ORGANIZATION_MANAGE = "organization.manage"
    MEMBERS_MANAGE = "members.manage"
    DEPARTMENTS_MANAGE = "departments.manage"
    CORRESPONDENCE_CREATE = "correspondence.create"
    CORRESPONDENCE_READ = "correspondence.read"
    CORRESPONDENCE_ROUTE = "correspondence.route"
    CORRESPONDENCE_ARCHIVE = "correspondence.archive"
    AUDIT_READ = "audit.read"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.OWNER: frozenset(Permission),
    Role.ORG_ADMIN: frozenset(Permission) - {Permission.ORGANIZATION_MANAGE},
    Role.RECORDS_MANAGER: frozenset({
        Permission.CORRESPONDENCE_CREATE,
        Permission.CORRESPONDENCE_READ,
        Permission.CORRESPONDENCE_ROUTE,
        Permission.CORRESPONDENCE_ARCHIVE,
    }),
    Role.DEPARTMENT_HEAD: frozenset({
        Permission.CORRESPONDENCE_CREATE,
        Permission.CORRESPONDENCE_READ,
        Permission.CORRESPONDENCE_ROUTE,
    }),
    Role.EMPLOYEE: frozenset({
        Permission.CORRESPONDENCE_CREATE,
        Permission.CORRESPONDENCE_READ,
    }),
    Role.AUDITOR: frozenset({
        Permission.CORRESPONDENCE_READ,
        Permission.AUDIT_READ,
    }),
}


def has_permission(role: str | Role, permission: str | Permission) -> bool:
    """Fail closed for unknown roles or permissions."""
    try:
        normalized_role = Role(role)
        normalized_permission = Permission(permission)
    except ValueError:
        return False
    return normalized_permission in ROLE_PERMISSIONS[normalized_role]


def require_permission(role: str | Role, permission: str | Permission) -> None:
    """Raise a domain-level error when the role cannot perform an action."""
    if not has_permission(role, permission):
        raise PermissionError("برای انجام این عملیات مجوز کافی ندارید")
