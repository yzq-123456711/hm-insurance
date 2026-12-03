from uuid import UUID
from app.common.schemas import  BaseSchema
from pydantic import Field
from typing import Any


class ChatRequest(BaseSchema):
    """基础对话请求"""

    thread_id: UUID
    message: str | None = Field(default=None, min_length=1)
    decision: dict[str, Any] | None = None