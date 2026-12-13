from datetime import date, datetime

from sqlalchemy import JSON, Column, UniqueConstraint
from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class DriveAuth(SQLModel, table=True):
    """Токен обновления Google Диска проектного аккаунта (в зашифрованном виде)."""

    __tablename__ = "drive_auth"
    id: int = Field(default=1, primary_key=True)
    account_email: str
    refresh_token_enc: str
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Person(SQLModel, table=True):
    """Человек. Тестовые и рабочие записи не смешиваются."""
    __table_args__ = (UniqueConstraint("rnokpp", "is_test"),)
    id: int | None = Field(default=None, primary_key=True)
    is_test: bool = True
    rnokpp: str
    surname: str
    name: str
    patronymic: str = ""
    birth_date: date | None = None
    sex: str = ""
    birth_place: str = ""


class Document(SQLModel, table=True):
    """Разобранный файл: всё, что в нём было, плюс статус проверки."""
    id: int | None = Field(default=None, primary_key=True)
    is_test: bool = True
    person_id: int | None = Field(default=None, foreign_key="person.id", index=True)
    doc_type: str
    formed_at: datetime | None = None
    status: str = "new"  # new, review, confirmed, rejected, duplicate
    composition: str = ""  # рядовий / офіцер
    army_service: bool | None = None
    file_id: str
    file_name: str
    text: str = ""
    fields: dict = Field(default_factory=dict, sa_column=Column(JSON))  # все пары «поле: значение»
    values: dict = Field(default_factory=dict, sa_column=Column(JSON))  # снимок значений документа
    new_fields: list = Field(default_factory=list, sa_column=Column(JSON))
    missing_fields: list = Field(default_factory=list, sa_column=Column(JSON))
