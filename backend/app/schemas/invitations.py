from pydantic import BaseModel, ConfigDict, EmailStr, Field
from uuid import UUID


class InvitationCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    email: EmailStr
    role: str = Field(min_length=1, max_length=40)
    department_id: UUID | None = None


class InvitationAcceptNew(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=1024)


class InvitationAcceptExisting(BaseModel):
    token: str = Field(min_length=20, max_length=256)
