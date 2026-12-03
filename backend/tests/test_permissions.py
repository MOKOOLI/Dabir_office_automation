import pytest

from app.security.permissions import Permission, Role, has_permission, require_permission


def test_owner_has_all_permissions() -> None:
    assert all(has_permission(Role.OWNER, permission) for permission in Permission)


def test_employee_cannot_manage_members_or_read_audit() -> None:
    assert has_permission(Role.EMPLOYEE, Permission.CORRESPONDENCE_CREATE)
    assert not has_permission(Role.EMPLOYEE, Permission.MEMBERS_MANAGE)
    assert not has_permission(Role.EMPLOYEE, Permission.AUDIT_READ)


def test_auditor_is_read_only() -> None:
    assert has_permission(Role.AUDITOR, Permission.AUDIT_READ)
    assert has_permission(Role.AUDITOR, Permission.CORRESPONDENCE_READ)
    assert not has_permission(Role.AUDITOR, Permission.CORRESPONDENCE_CREATE)
    assert not has_permission(Role.AUDITOR, Permission.CORRESPONDENCE_ARCHIVE)


def test_unknown_role_fails_closed() -> None:
    assert not has_permission("superuser", Permission.MEMBERS_MANAGE)


def test_require_permission_raises_for_denied_action() -> None:
    with pytest.raises(PermissionError, match="مجوز کافی"):
        require_permission(Role.EMPLOYEE, Permission.ORGANIZATION_MANAGE)
