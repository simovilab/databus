"""Unit tests for ops.permissions.IsStaffOrDebug — no DB required."""

from types import SimpleNamespace

from ops.permissions import IsStaffOrDebug


def _request(user=None):
    return SimpleNamespace(user=user)


class TestIsStaffOrDebugWhenDebugTrue:
    def test_allows_anonymous_when_debug(self, settings):
        settings.DEBUG = True
        permission = IsStaffOrDebug()
        assert permission.has_permission(_request(user=None), None) is True

    def test_allows_non_staff_when_debug(self, settings):
        settings.DEBUG = True
        permission = IsStaffOrDebug()
        user = SimpleNamespace(is_authenticated=True, is_staff=False)
        assert permission.has_permission(_request(user=user), None) is True


class TestIsStaffOrDebugWhenDebugFalse:
    def test_denies_anonymous_user(self, settings):
        settings.DEBUG = False
        permission = IsStaffOrDebug()
        anon = SimpleNamespace(is_authenticated=False, is_staff=False)
        assert permission.has_permission(_request(user=anon), None) is False

    def test_denies_missing_user(self, settings):
        settings.DEBUG = False
        permission = IsStaffOrDebug()
        assert permission.has_permission(_request(user=None), None) is False

    def test_denies_authenticated_non_staff(self, settings):
        settings.DEBUG = False
        permission = IsStaffOrDebug()
        user = SimpleNamespace(is_authenticated=True, is_staff=False)
        assert permission.has_permission(_request(user=user), None) is False

    def test_allows_authenticated_staff(self, settings):
        settings.DEBUG = False
        permission = IsStaffOrDebug()
        user = SimpleNamespace(is_authenticated=True, is_staff=True)
        assert permission.has_permission(_request(user=user), None) is True
