"""
Auth Service — handles JWT, OAuth, password hashing, API keys, and user CRUD.
"""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta

import httpx
from jose import JWTError, jwt
import bcrypt
from sqlalchemy.orm import Session

from app.database.models.user import Team, User, UserRole
from config import settings

logger = logging.getLogger(__name__)

# ── Password helpers ───────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    # Reduced rounds for faster UX, standard is 12
    salt = bcrypt.gensalt(rounds=4)
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode('utf-8'), hashed.encode('utf-8'))
    except Exception:
        return False


# ── JWT helpers ────────────────────────────────────────────────────────────

def create_access_token(user_id: str, role: str, expires_hours: int | None = None) -> str:
    expires = timedelta(hours=expires_hours or settings.JWT_EXPIRY_HOURS)
    data = {
        "sub": user_id,
        "role": role,
        "exp": datetime.utcnow() + expires,
        "iat": datetime.utcnow(),
    }
    return jwt.encode(data, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return None


# ── API key helpers ────────────────────────────────────────────────────────

def generate_api_key() -> tuple[str, str]:
    """Returns (plain_key, hashed_key). Only plain_key is shown once."""
    plain = f"mlorch_{secrets.token_urlsafe(32)}"
    hashed = hashlib.sha256(plain.encode()).hexdigest()
    return plain, hashed


def verify_api_key(plain: str, hashed: str) -> bool:
    return hashlib.sha256(plain.encode()).hexdigest() == hashed


# ── User CRUD ──────────────────────────────────────────────────────────────

class AuthService:
    def __init__(self, db: Session):
        self.db = db

    def get_user_by_id(self, user_id: str) -> User | None:
        return self.db.query(User).filter(User.id == user_id).first()

    def get_user_by_email(self, email: str) -> User | None:
        return self.db.query(User).filter(User.email == email).first()

    def get_user_by_api_key(self, api_key: str) -> User | None:
        """Linear scan — acceptable for small user counts; index on api_key_hash for scale."""
        key_hash = hashlib.sha256(api_key.encode()).hexdigest()
        return self.db.query(User).filter(
            User.api_key_hash == key_hash,
            User.is_active,
        ).first()

    def create_user(
        self,
        email: str,
        name: str,
        password: str | None = None,
        role: UserRole = UserRole.data_scientist,
        oauth_provider: str | None = None,
        oauth_id: str | None = None,
        avatar_url: str | None = None,
    ) -> User:
        user = User(
            email=email,
            name=name,
            hashed_password=hash_password(password) if password else None,
            role=role,
            oauth_provider=oauth_provider,
            oauth_id=oauth_id,
            avatar_url=avatar_url,
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def authenticate_email_password(self, email: str, password: str) -> User | None:
        user = self.get_user_by_email(email)
        if not user or not user.hashed_password:
            return None
        if not verify_password(password, user.hashed_password):
            return None
        user.last_login = datetime.utcnow()
        self.db.commit()
        return user

    def list_users(self, skip: int = 0, limit: int = 50) -> list[User]:
        return self.db.query(User).offset(skip).limit(limit).all()

    def update_user(self, user_id: str, **fields) -> User | None:
        user = self.get_user_by_id(user_id)
        if not user:
            return None
        if "password" in fields:
            fields["hashed_password"] = hash_password(fields.pop("password"))
        for k, v in fields.items():
            if hasattr(user, k):
                setattr(user, k, v)
        user.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(user)
        return user

    def rotate_api_key(self, user_id: str) -> str:
        """Generate a new API key, store its hash, return the plain key."""
        plain, hashed = generate_api_key()
        user = self.get_user_by_id(user_id)
        if not user:
            raise ValueError("User not found")
        user.api_key_hash = hashed
        self.db.commit()
        return plain

    # ── OAuth flows ────────────────────────────────────────────────────────

    async def google_login(self, code: str, redirect_uri: str | None = None) -> User | None:
        """Exchange Google OAuth code for user info and upsert user."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                # Exchange code for tokens
                token_res = await client.post(
                    "https://oauth2.googleapis.com/token",
                    data={
                        "code": code,
                        "client_id": settings.GOOGLE_CLIENT_ID,
                        "client_secret": settings.GOOGLE_CLIENT_SECRET,
                        "redirect_uri": redirect_uri or f"{settings.FRONTEND_URL}/auth/google/callback",
                        "grant_type": "authorization_code",
                    },
                )
                token_data = token_res.json()
                access_token = token_data.get("access_token")
                if not access_token:
                    logger.error(f"Google OAuth token exchange failed: {token_data}")
                    raise ValueError(f"Google OAuth token exchange failed: {token_data}")

                # Fetch user info
                user_res = await client.get(
                    "https://www.googleapis.com/oauth2/v2/userinfo",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                info = user_res.json()
                if "email" not in info or "id" not in info:
                    raise ValueError("Google userinfo response missing email or id.")

            return self._upsert_oauth_user(
                email=info["email"],
                name=info.get("name", info["email"]),
                provider="google",
                provider_id=info["id"],
                avatar_url=info.get("picture"),
            )
        except Exception as e:
            logger.error(f"Google OAuth error: {e}")
            raise

    async def github_login(self, code: str, redirect_uri: str | None = None) -> User | None:
        """Exchange GitHub OAuth code for user info and upsert user."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                token_res = await client.post(
                    "https://github.com/login/oauth/access_token",
                    data={
                        "client_id": settings.GITHUB_CLIENT_ID,
                        "client_secret": settings.GITHUB_CLIENT_SECRET,
                        "code": code,
                        "redirect_uri": redirect_uri,
                    },
                    headers={"Accept": "application/json"},
                )
                token_data = token_res.json()
                access_token = token_data.get("access_token")
                if not access_token:
                    return None

                user_res = await client.get(
                    "https://api.github.com/user",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                info = user_res.json()

                # GitHub may not expose email; fetch separately
                email = info.get("email")
                if not email:
                    emails_res = await client.get(
                        "https://api.github.com/user/emails",
                        headers={"Authorization": f"Bearer {access_token}"},
                    )
                    for e in emails_res.json():
                        if e.get("primary"):
                            email = e["email"]
                            break

            if not email:
                return None

            return self._upsert_oauth_user(
                email=email,
                name=info.get("name") or info.get("login", email),
                provider="github",
                provider_id=str(info["id"]),
                avatar_url=info.get("avatar_url"),
            )
        except Exception as e:
            logger.error(f"GitHub OAuth error: {e}")
            return None

    def _upsert_oauth_user(
        self,
        email: str,
        name: str,
        provider: str,
        provider_id: str,
        avatar_url: str | None,
    ) -> User:
        user = self.get_user_by_email(email)
        if user:
            user.oauth_provider = provider
            user.oauth_id = provider_id
            user.avatar_url = avatar_url or user.avatar_url
            user.last_login = datetime.utcnow()
            self.db.commit()
            return user

        # First user ever → make them admin
        is_first = self.db.query(User).count() == 0
        return self.create_user(
            email=email,
            name=name,
            role=UserRole.admin if is_first else UserRole.data_scientist,
            oauth_provider=provider,
            oauth_id=provider_id,
            avatar_url=avatar_url,
        )

    # ── Team CRUD ──────────────────────────────────────────────────────────

    def create_team(self, name: str, description: str = "") -> Team:
        team = Team(name=name, description=description)
        self.db.add(team)
        self.db.commit()
        self.db.refresh(team)
        return team

    def get_teams(self) -> list[Team]:
        return self.db.query(Team).all()

    def assign_team(self, user_id: str, team_id: str):
        user = self.get_user_by_id(user_id)
        if user:
            user.team_id = team_id
            self.db.commit()
