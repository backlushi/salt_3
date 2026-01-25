import os
import bcrypt
import logging
from jose import JWTError, jwt
from fastapi import HTTPException, Depends, status
from fastapi.security import OAuth2PasswordBearer
from datetime import datetime, timedelta
from typing import Optional, Dict, Annotated
from sqlalchemy.orm import Session
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Загрузка переменных окружения
load_dotenv()
SECRET_KEY = os.getenv("SECRET_KEY", "a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8s9t0u1v2w3x4y5z6")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60
REFRESH_TOKEN_EXPIRE_DAYS = 7

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

def hash_password(password: str) -> str:
    """Хэширует пароль с использованием bcrypt."""
    hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
    logger.debug(f"Password hashed for: {password[:3]}...")
    return hashed.decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Проверяет соответствие пароля его хэшу."""
    result = bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
    logger.debug(f"Password verification result: {result}")
    return result

def create_access_token(data: dict) -> str:
    """Создаёт JWT-токен с указанным временем истечения."""
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    token = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    logger.debug(f"Access token created for user: {to_encode.get('sub')}")
    return token

def create_refresh_token(data: dict) -> str:
    """Создаёт refresh-токен с указанным временем истечения."""
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire})
    token = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    logger.debug(f"Refresh token created for user: {to_encode.get('sub')}")
    return token

def verify_jwt_token(token: str) -> Optional[Dict]:
    """Проверяет JWT-токен и возвращает его payload."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        logger.debug(f"Token verified, payload: {payload}")
        return payload
    except JWTError as e:
        logger.error(f"Token verification failed: {str(e)}")
        raise HTTPException(status_code=401, detail="Invalid token")

def verify_refresh_token(refresh_token: str) -> Optional[Dict]:
    """
    НОВОЕ: Проверяет refresh-токен и возвращает его payload.

    Семантически отличается от verify_jwt_token тем, что:
    - Явно указывает что это refresh token
    - Может содержать дополнительную валидацию специфичную для refresh tokens
    - Логирует отдельно для метрик

    На данный момент использует verify_jwt_token под капотом,
    но в будущем может содержать дополнительные проверки.
    """
    try:
        payload = verify_jwt_token(refresh_token)
        logger.info(f"Refresh token verified for user: {payload.get('sub')}")
        return payload
    except HTTPException:
        logger.error("Refresh token verification failed")
        raise


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)]
):
    """
    Dependency: Возвращает объект User из БД или кидает 401/403.

    ВАЖНО: Используется в recipe_flow.py и других роутерах.
    Импортируется из core.utils.auth.

    Usage in routes:
        @app.get("/...")
        async def endpoint(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
            ...
    """
    from core.repositories.user_repo import UserRepository
    from core.db.user_model import User
    from core.db.database import get_db

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = verify_jwt_token(token)
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    # Create fresh db session
    db_gen = get_db()
    db = next(db_gen)

    # Get SQLAlchemy User object directly (not Pydantic)
    user = db.query(User).filter(User.id == user_id).first()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User not found or deactivated"
        )

    return user
