"""Local operator commands for bootstrapping a StockFlow workspace."""
import argparse
from getpass import getpass

from sqlalchemy import select

from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models import User


def create_admin() -> None:
    parser = argparse.ArgumentParser(description="Create a StockFlow administrator")
    parser.add_argument("email", help="Administrator email")
    parser.add_argument("--name", default="Workspace Admin")
    args = parser.parse_args()
    password = getpass("New password (at least 8 characters): ")
    if len(password) < 8:
        parser.error("Password must contain at least 8 characters")
    with SessionLocal() as db:
        email = args.email.lower()
        existing = db.scalar(select(User).where(User.email == email))
        if existing:
            parser.error("That email already exists; use a different account")
        db.add(User(email=email, full_name=args.name, password_hash=hash_password(password), role="ADMIN"))
        db.commit()
    print(f"Administrator created: {email}")


if __name__ == "__main__":
    create_admin()
