from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    status: str
    service: str


class ReadinessResponse(BaseModel):
    status: str
    database: str


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)
