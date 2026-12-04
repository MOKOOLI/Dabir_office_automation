from datetime import datetime
from uuid import UUID
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CorrespondenceCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    organization_id: UUID
    letter_type: Literal["incoming", "outgoing", "internal"]
    subject: str = Field(min_length=2, max_length=300)
    sender: str | None = Field(default=None, max_length=200)
    recipient: str | None = Field(default=None, max_length=200)
    confidentiality: Literal["normal", "confidential", "secret"] = "normal"
    body_summary: str | None = Field(default=None, max_length=5000)


class CorrespondenceRouteCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    organization_id: UUID
    target_department_id: UUID | None = None
    target_user_id: UUID | None = None
    due_at: datetime | None = None
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_one_target(self):
        if (self.target_department_id is None) == (self.target_user_id is None):
            raise ValueError("دقیقاً یک مقصد، واحد یا کاربر، باید انتخاب شود")
        if self.due_at is not None and self.due_at.tzinfo is None:
            raise ValueError("مهلت اقدام باید همراه منطقه زمانی ارسال شود")
        return self


class CorrespondenceRead(BaseModel):
    id: UUID
    organization_id: UUID
    letter_year: int
    letter_type: str
    sequence_number: int
    letter_number: str
    subject: str
    sender: str | None
    recipient: str | None
    status: str
    confidentiality: str
    assigned_to_department_id: UUID | None
    assigned_to_user_id: UUID | None
    due_at: datetime | None
    created_at: datetime

    @classmethod
    def from_model(cls, item):
        return cls(
            id=item.id,
            organization_id=item.organization_id,
            letter_year=item.letter_year,
            letter_type=item.letter_type,
            sequence_number=item.sequence_number,
            letter_number=f"{ {'incoming': 'IN', 'outgoing': 'OUT', 'internal': 'INT'}[item.letter_type] }-{item.letter_year}-{item.sequence_number:06d}",
            subject=item.subject,
            sender=item.sender,
            recipient=item.recipient,
            status=item.status,
            confidentiality=item.confidentiality,
            assigned_to_department_id=item.assigned_to_department_id,
            assigned_to_user_id=item.assigned_to_user_id,
            due_at=item.due_at,
            created_at=item.created_at,
        )


class CorrespondenceRouteRead(BaseModel):
    id: UUID
    correspondence_id: UUID
    from_department_id: UUID | None
    to_department_id: UUID | None
    to_user_id: UUID | None
    assigned_by_user_id: UUID
    due_at: datetime | None
    note: str | None
    created_at: datetime


class CorrespondenceTransition(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    organization_id: UUID
    target_status: Literal["completed", "archived"]
