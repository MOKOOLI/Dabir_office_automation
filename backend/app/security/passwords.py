"""Password hashing helpers. Raw passwords must never be logged or persisted."""
from pwdlib import PasswordHash

_password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("رمز عبور باید حداقل ۱۲ نویسه داشته باشد")
    if len(password) > 1024:
        raise ValueError("رمز عبور بیش از حد مجاز است")
    return _password_hash.hash(password)


def verify_password(password: str, encoded_hash: str | None) -> bool:
    if not encoded_hash:
        return False
    try:
        return _password_hash.verify(password, encoded_hash)
    except (ValueError, TypeError):
        return False
