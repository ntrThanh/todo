from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import Priority, RepeatType, TaskStatus, TaskType


class TaskBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=255, description="Tiêu đề công việc")
    description: str | None = Field(None, max_length=2000, description="Mô tả chi tiết")
    priority: Priority = Field(default=Priority.MEDIUM, description="Độ ưu tiên")
    category_id: int | None = Field(None, description="ID danh mục")
    task_type: TaskType = Field(
        default=TaskType.ONE_TIME, description="Loại task (one_time / recurring)"
    )
    repeat_type: RepeatType = Field(
        default=RepeatType.NONE, description="Kiểu lặp lại (none / daily / weekly)"
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Tiêu đề không được để trống hoặc chỉ chứa khoảng trắng.")
        return cleaned


class TaskCreate(TaskBase):
    scheduled_date: date | None = Field(
        default=None,
        description="Ngày lên lịch thực hiện cho one-time task (mặc định hôm nay nếu không điền)",
    )

    @model_validator(mode="after")
    def validate_task_rules(self) -> "TaskCreate":
        if self.task_type == TaskType.RECURRING:
            if self.repeat_type == RepeatType.NONE:
                raise ValueError(
                    "Task định kỳ (recurring) bắt buộc phải chọn repeat_type là 'daily' hoặc 'weekly'."
                )
        elif self.task_type == TaskType.ONE_TIME:
            if self.scheduled_date is None:
                self.scheduled_date = date.today()
            elif self.scheduled_date < date.today():
                raise ValueError("Không thể tạo công việc cho ngày trong quá khứ.")
        return self


class TaskUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = None
    priority: Priority | None = None
    category_id: int | None = None
    repeat_type: RepeatType | None = None
    active: bool | None = None
    scheduled_date: date | None = None

    @field_validator("title")
    @classmethod
    def validate_optional_title(cls, v: str | None) -> str | None:
        if v is not None:
            cleaned = v.strip()
            if not cleaned:
                raise ValueError("Tiêu đề không được để trống.")
            return cleaned
        return v


class TaskInstanceOut(BaseModel):
    id: int
    task_id: int
    scheduled_date: date
    status: TaskStatus
    completed_at: datetime | None = None
    carried_from_date: date | None = None
    overdue_days: int = 0
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CategoryMiniOut(BaseModel):
    id: int
    name: str
    icon: str | None = None
    color: str | None = None

    model_config = ConfigDict(from_attributes=True)


class TaskOut(BaseModel):
    id: int
    title: str
    description: str | None = None
    priority: Priority
    category_id: int | None = None
    category: CategoryMiniOut | None = None
    task_type: TaskType
    repeat_type: RepeatType
    active: bool
    created_at: datetime
    updated_at: datetime
    instances: list[TaskInstanceOut] = []

    model_config = ConfigDict(from_attributes=True)
