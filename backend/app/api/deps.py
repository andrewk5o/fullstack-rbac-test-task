from collections.abc import Callable, Generator
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.core.db import engine
from app.models import Role, TokenPayload, User

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token"
)


def get_db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
TokenDep = Annotated[str, Depends(reusable_oauth2)]


def get_current_user(session: SessionDep, token: TokenDep) -> User:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except (InvalidTokenError, ValidationError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = session.get(User, token_data.sub)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*allowed: Role) -> Callable[[User], User]:
    def _check(current_user: CurrentUser) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The user doesn't have enough privileges",
            )
        return current_user

    return _check


# Permission matrix mirroring the README. Routes use the RequireAdmin /
# RequireManagerOrUp aliases below for enforcement; this dict is the
# human- and frontend-readable description. The parametrized authorization
# test (tests/api/routes/test_authorization.py) covers each gated endpoint.
# Rows for any-authenticated-user endpoints (the `*_me` ones) are documentation
# only — those routes use CurrentUser, not require_role.
PERMISSIONS: dict[str, tuple[Role, ...]] = {
    "users:list":      (Role.admin, Role.manager),
    "users:create":    (Role.admin,),
    "users:update":    (Role.admin,),
    "users:delete":    (Role.admin,),
    "users:read_me":   (Role.admin, Role.manager, Role.member),
    "users:update_me": (Role.admin, Role.manager, Role.member),
    "metrics:read":    (Role.admin, Role.manager),
}

RequireAdmin = Annotated[User, Depends(require_role(Role.admin))]
RequireManagerOrUp = Annotated[
    User, Depends(require_role(Role.admin, Role.manager))
]
