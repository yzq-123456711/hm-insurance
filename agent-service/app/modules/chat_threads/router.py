from fastapi import APIRouter, Header
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated
from .service import ChatThreadService
from .schemas import *
from fastapi import APIRouter, Depends, Header, Request
from ...infra.database import get_session
from app.modules.chat_threads.schemas import ChatHistoryResponse

router = APIRouter(prefix="/api/v1/chat-threads", tags=["会话管理的接口"])


def get_service(request: Request, session: AsyncSession = Depends(get_session)):
    agent = request.app.state.agent
    return ChatThreadService(session, agent)


# 创建会话
@router.post(path="", response_model=ChatThreadResponse)
async def create_chat_thread(
        request: ChatThreadCreate,
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    return await service.add(user_id, request.title)


# 查询会话
@router.get(path="", response_model=list[ChatThreadResponse])
async def list_by_user(
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    return await service.list_by_user(user_id)


# 删除会话
@router.delete(path="/{thread_id}", status_code=204)
async def remove(
        thread_id: str,
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    await service.delete(user_id, thread_id)


# 重命名对话
@router.patch(path="/{thread_id}", response_model=ChatThreadResponse)
async def rename(
        thread_id: UUID,
        request: ChatThreadCreate,
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    return await service.rename(user_id=user_id, id=thread_id, title=request.title)


@router.get("/{thread_id}/messages", response_model=ChatHistoryResponse)
async def get_chat_history(
        thread_id: UUID,
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    """查询指定会话的历史消息"""

    return await service.get_history(thread_id, user_id)
