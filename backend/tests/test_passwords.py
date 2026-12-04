from app.security.passwords import hash_password, verify_password


def test_password_hash_is_not_reversible_and_verifies() -> None:
    raw = "Correct-Horse-Battery-42!"
    encoded = hash_password(raw)
    assert encoded != raw
    assert verify_password(raw, encoded)
    assert not verify_password("wrong-password", encoded)


def test_missing_hash_never_authenticates() -> None:
    assert not verify_password("anything", None)


def test_short_password_is_rejected() -> None:
    try:
        hash_password("short")
    except ValueError as exc:
        assert "۱۲" in str(exc)
    else:
        raise AssertionError("short password should be rejected")
