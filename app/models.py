from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class DriveAuth(SQLModel, table=True):
    """Токен обновления Google Диска проектного аккаунта (в зашифрованном виде)."""

    __tablename__ = "drive_auth"
    id: int = Field(default=1, primary_key=True)
    account_email: str
    refresh_token_enc: str
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
