from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.db.session import engine


def check_connection():
    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT version()"))

            print("Database connected successfully!")
            print(result.scalar())

    except SQLAlchemyError as error:
        print("Database connection failed!")
        print(error)


if __name__ == "__main__":
    check_connection()
