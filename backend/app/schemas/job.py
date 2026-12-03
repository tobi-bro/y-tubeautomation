"""Job schemas."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field
from pydantic.config import ConfigDict


class JobResponse(BaseModel):
    id: int
    project_id: int
    status: str
    progress: int = Field(ge=0, le=100)
    total_clips: int
    completed_clips: int
    error_message: Optional[str] = None
    created_at: str
    updated_at: str

    model_config = ConfigDict(from_attributes=True)
