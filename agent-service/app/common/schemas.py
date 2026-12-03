from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, computed_field


class BaseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


T = TypeVar("T")


class PageParams(BaseSchema):
    """分页入参"""
    page: int = Field(1, ge=1, description="页码，从 1 开始")
    page_size: int = Field(10, ge=1, le=100, description="每页条数")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class PageResult(BaseSchema, Generic[T]):
    """通用分页结果"""
    items: list[T]
    page: int
    page_size: int
    total: int

    @computed_field
    @property
    def total_pages(self) -> int:
        return (self.total + self.page_size - 1) // self.page_size