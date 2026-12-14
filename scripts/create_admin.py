from getpass import getpass

from src.core.security import hash_password
from src.db.session import SessionLocal
from src.models import User


def create_admin():
    print("=== PayLink Initial Admin Setup ===")

    full_name = input("Admin full name: ").strip()
    phone_number = input("Admin phone number: ").strip()
    email = input("Admin email: ").strip()
    password = getpass("Admin password: ")
    confirm_password = getpass("Confirm password: ")

    if not all([full_name, phone_number, email, password]):
        print("Error: All fields are required.")
        return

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