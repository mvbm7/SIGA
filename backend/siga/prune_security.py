from sqlalchemy.orm import Session

from .account_security import prune
from .auth import expire_sessions, now
from .config import engine


def main():
    with Session(engine) as db:
        instant = now()
        expire_sessions(db, instant)
        prune(db, instant)
        db.commit()


if __name__ == "__main__":
    main()
