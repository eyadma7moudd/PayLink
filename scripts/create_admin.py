import re
from getpass import getpass

from src.core.security import hash_password
from src.db.session import SessionLocal
from src.models import User


def validate_phone_number(phone_number):
    return bool(re.fullmatch(r"01[0125]\d{8}", phone_number))


def validate_password(password):
    if len(password) < 8 or len(password) > 128:
        return False, "Password must be between 8 and 128 characters."

    if not re.search(r"[A-Z]", password):
        return False, "Password must contain an uppercase letter."

    if not re.search(r"[a-z]", password):
        return False, "Password must contain a lowercase letter."

    if not re.search(r"\d", password):
        return False, "Password must contain a number."

    if not re.search(r"[^A-Za-z0-9]", password):
        return False, "Password must contain a special character."

    return True, "Valid password."


def create_admin():
    print("=== PayLink Initial Admin Setup ===")

    full_name = input("Admin full name: ").strip()
    phone_number = input("Admin phone number: ").strip()
    email = input("Admin email: ").strip()

    password = getpass("Admin password: ")
    confirm_password = getpass("Confirm password: ")

    # Validate required fields
    if not all([full_name, phone_number, email, password]):
        print("Error: All fields are required.")
        return

    # Validate full name
    if len(full_name) < 2 or len(full_name) > 100:
        print("Error: Name must be between 2 and 100 characters.")
        return

    # Validate phone number
    if not validate_phone_number(phone_number):
        print(
            "Error: Enter a valid Egyptian mobile number "
            "(11 digits starting with 010, 011, 012, or 015)."
        )
        return

    # Validate password
    is_valid, message = validate_password(password)

    if not is_valid:
        print(f"Error: {message}")
        return

    # Confirm password
    if password != confirm_password:
        print("Error: Passwords do not match.")
        return

    db = SessionLocal()

    try:
        existing_user = (
            db.query(User)
            .filter(User.phone_number == phone_number)
            .first()
        )

        if existing_user:
            print("Error: This phone number is already registered.")
            return

        admin = User(
            full_name=full_name,
            phone_number=phone_number,
            email=email,
            password_hash=hash_password(password),
            role="ADMIN",
            status="ACTIVE",
        )

        db.add(admin)
        db.commit()

        print("Admin account created successfully!")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    create_admin()