from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CategoryBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Tên danh mục")
    icon: str | None = Field(default="folder", max_length=50, description="Tên icon Lucide")
    color: str | None = Field(default="emerald", max_length=20, description="Màu sắc đại diện")

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Tên danh mục không được để trống.")
        return cleaned


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100, description="Tên danh mục")
    icon: str | None = Field(default=None, max_length=50, description="Tên icon Lucide")
    color: str | None = Field(default=None, max_length=20, description="Màu sắc đại diện")

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str | None) -> str | None:
        if v is not None:
            cleaned = v.strip()
            if not cleaned:
                raise ValueError("Tên danh mục không được để trống.")
            return cleaned
        return v


class CategoryOut(CategoryBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
