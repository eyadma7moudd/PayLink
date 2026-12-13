from src.core.security import hash_password, verify_password


def test_hash_password_returns_different_value():
    password = "PayLink@123"

    hashed_password = hash_password(password)

    assert hashed_password != password


def test_same_password_generates_different_hashes():
    password = "PayLink@123"

    first_hash = hash_password(password)
    second_hash = hash_password(password)

    assert first_hash != second_hash


def test_verify_correct_password():
    password = "PayLink@123"
    hashed_password = hash_password(password)

    assert verify_password(password, hashed_password) is True


def test_verify_incorrect_password():
    hashed_password = hash_password("PayLink@123")

    assert verify_password("WrongPassword", hashed_password) is False