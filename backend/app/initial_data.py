import logging

from sqlmodel import Session

from app import crud
from app.core.db import engine, init_db
from app.models import Role, UserCreate

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def init() -> None:
    with Session(engine) as session:
        init_db(session)


def seed_demo_users() -> None:
    demo = [
        ("manager@example.com", "changethis", Role.manager),
        ("member@example.com", "changethis", Role.member),
    ]
    with Session(engine) as session:
        for email, password, role in demo:
            existing = crud.get_user_by_email(session=session, email=email)
            if existing:
                continue
            crud.create_user(
                session=session,
                user_create=UserCreate(email=email, password=password, role=role),
            )


def main() -> None:
    logger.info("Creating initial data")
    init()
    seed_demo_users()
    logger.info("Initial data created")


if __name__ == "__main__":
    main()
