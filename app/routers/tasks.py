from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import Category, Priority, RepeatType, TaskType
from app.schemas.task import TaskCreate, TaskInstanceOut, TaskOut, TaskUpdate
from app.services.dashboard_service import DashboardService
from app.services.task_service import TaskService

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

router = APIRouter(prefix="/tasks", tags=["Tasks"])


def _is_htmx(request: Request) -> bool:
    return (
        request.headers.get("HX-Request") == "true" or request.headers.get("hx-request") == "true"
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_task(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Tạo task mới. Hỗ trợ cả JSON body (API) và Form Data (HTMX).
    """
    content_type = request.headers.get("content-type", "")
    categories = db.query(Category).order_by(Category.name).all()

    if "application/json" in content_type:
        try:
            body = await request.json()
            task_data = TaskCreate(**body)
        except ValidationError as ve:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=jsonable_encoder(ve.errors()),
            )

        service = TaskService(db)
        try:
            task = service.create_task(task_data)
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

        return TaskOut.model_validate(task)

    # Handle Form Data (HTMX or HTML Form)
    form = await request.form()
    cat_id_raw = form.get("category_id")
    category_id = int(cat_id_raw) if cat_id_raw and str(cat_id_raw).isdigit() else None

    scheduled_raw = form.get("scheduled_date")
    scheduled_date = date.fromisoformat(str(scheduled_raw)) if scheduled_raw else None

    try:
        task_data = TaskCreate(
            title=str(form.get("title", "")),
            description=str(form.get("description", "")) or None,
            priority=Priority(form.get("priority", "medium")),
            category_id=category_id,
            task_type=TaskType(form.get("task_type", "one_time")),
            repeat_type=RepeatType(form.get("repeat_type", "none")),
            scheduled_date=scheduled_date,
        )
    except (ValidationError, ValueError) as err:
        err_msg = str(err)
        if isinstance(err, ValidationError):
            err_msg = err.errors()[0]["msg"] if err.errors() else "Dữ liệu không hợp lệ."
            if "Value error, " in err_msg:
                err_msg = err_msg.replace("Value error, ", "")

        if _is_htmx(request):
            return templates.TemplateResponse(
                request=request,
                name="partials/task_create_form.html",
                context={
                    "request": request,
                    "error": err_msg,
                    "form_data": form,
                    "categories": categories,
                    "today": date.today(),
                },
            )
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=err_msg)

    service = TaskService(db)
    try:
        task = service.create_task(task_data)
    except ValueError as e:
        if _is_htmx(request):
            return templates.TemplateResponse(
                request=request,
                name="partials/task_create_form.html",
                context={
                    "request": request,
                    "error": str(e),
                    "form_data": form,
                    "categories": categories,
                    "today": date.today(),
                },
            )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    if _is_htmx(request):
        dashboard_service = DashboardService(db)
        progress_data = dashboard_service.get_dashboard_data()
        instance = service.get_task_instance(task_id=task.id)

        response.headers["HX-Trigger"] = "taskCreated"
        context = {
            "request": request,
            "success_instance": instance,
            "inst": instance,
            "categories": categories,
            "today": date.today(),
            "oob_progress": True,
            **progress_data,
        }
        return templates.TemplateResponse(
            request=request,
            name="partials/task_create_form.html",
            context=context,
            status_code=status.HTTP_201_CREATED,
            headers={"HX-Trigger": "taskCreated"},
        )

    return TaskOut.model_validate(task)


@router.get("/{id}/edit", response_class=HTMLResponse)
async def get_task_edit_modal(
    id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Trả về HTML partial form chỉnh sửa task cho Edit Modal.
    """
    service = TaskService(db)
    task = service.get_task_by_id(id)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Task #{id} không tồn tại."
        )

    categories = db.query(Category).order_by(Category.name).all()
    return templates.TemplateResponse(
        request=request,
        name="partials/task_edit_modal.html",
        context={"request": request, "task": task, "categories": categories},
    )


@router.get("/{id}", response_model=TaskOut)
async def get_task(
    id: int,
    db: Session = Depends(get_db),
):
    """
    Lấy thông tin chi tiết một task theo ID.
    """
    service = TaskService(db)
    task = service.get_task_by_id(id)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task #{id} không tồn tại.",
        )
    return task


@router.post("/{id}/complete")
async def complete_task(
    id: int,
    request: Request,
    target_date: date | None = None,
    db: Session = Depends(get_db),
):
    """
    Đánh dấu hoàn thành (COMPLETED) task.
    """
    service = TaskService(db)
    try:
        instance = service.complete_task(task_id=id, target_date=target_date)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    if _is_htmx(request):
        dashboard_service = DashboardService(db)
        progress_data = dashboard_service.get_dashboard_data()

        context = {
            "request": request,
            "inst": instance,
            "oob_progress": True,
            **progress_data,
        }
        return templates.TemplateResponse(
            request=request,
            name="partials/task_item.html",
            context=context,
        )

    return TaskInstanceOut.model_validate(instance)


@router.post("/{id}/uncomplete")
async def uncomplete_task(
    id: int,
    request: Request,
    target_date: date | None = None,
    db: Session = Depends(get_db),
):
    """
    Bỏ hoàn thành (quay về PENDING) task.
    """
    service = TaskService(db)
    try:
        instance = service.uncomplete_task(task_id=id, target_date=target_date)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    if _is_htmx(request):
        dashboard_service = DashboardService(db)
        progress_data = dashboard_service.get_dashboard_data()

        context = {
            "request": request,
            "inst": instance,
            "oob_progress": True,
            **progress_data,
        }
        return templates.TemplateResponse(
            request=request,
            name="partials/task_item.html",
            context=context,
        )

    return TaskInstanceOut.model_validate(instance)


@router.post("/{id}/skip")
async def skip_task(
    id: int,
    request: Request,
    target_date: date | None = None,
    db: Session = Depends(get_db),
):
    """
    Bỏ qua (SKIPPED) task.
    """
    service = TaskService(db)
    try:
        instance = service.skip_task(task_id=id, target_date=target_date)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    if _is_htmx(request):
        dashboard_service = DashboardService(db)
        progress_data = dashboard_service.get_dashboard_data()

        context = {
            "request": request,
            "inst": instance,
            "oob_progress": True,
            **progress_data,
        }
        return templates.TemplateResponse(
            request=request,
            name="partials/task_item.html",
            context=context,
        )

    return TaskInstanceOut.model_validate(instance)


@router.post("/{id}/update")
async def update_task(
    id: int,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Cập nhật thông tin task. Hỗ trợ cả Form (HTMX) và JSON (API).
    """
    content_type = request.headers.get("content-type", "")
    categories = db.query(Category).order_by(Category.name).all()
    service = TaskService(db)
    task = service.get_task_by_id(id)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Task #{id} không tồn tại."
        )

    if "application/json" in content_type:
        try:
            body = await request.json()
            update_data = TaskUpdate(**body)
        except ValidationError as ve:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=jsonable_encoder(ve.errors()),
            )

        try:
            task = service.update_task(task_id=id, data=update_data)
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
        return TaskOut.model_validate(task)

    # Form Submission from HTMX Edit Modal
    form = await request.form()
    cat_id_raw = form.get("category_id")
    category_id = int(cat_id_raw) if cat_id_raw and str(cat_id_raw).isdigit() else None

    repeat_raw = form.get("repeat_type")
    repeat_type = (
        RepeatType(repeat_raw)
        if repeat_raw and repeat_raw in RepeatType._value2member_map_
        else None
    )

    try:
        update_data = TaskUpdate(
            title=str(form.get("title", "")).strip() or None,
            description=str(form.get("description", "")).strip() or None,
            priority=Priority(form.get("priority", "medium")) if form.get("priority") else None,
            category_id=category_id,
            repeat_type=repeat_type,
        )
        if not update_data.title:
            raise ValueError("Tiêu đề không được để trống.")
    except (ValidationError, ValueError) as err:
        err_msg = str(err)
        if isinstance(err, ValidationError):
            err_msg = err.errors()[0]["msg"] if err.errors() else "Dữ liệu không hợp lệ."
            if "Value error, " in err_msg:
                err_msg = err_msg.replace("Value error, ", "")

        if _is_htmx(request):
            return templates.TemplateResponse(
                request=request,
                name="partials/task_edit_modal.html",
                context={
                    "request": request,
                    "task": task,
                    "categories": categories,
                    "error": err_msg,
                },
            )
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=err_msg)

    try:
        task = service.update_task(task_id=id, data=update_data)
    except ValueError as e:
        if _is_htmx(request):
            return templates.TemplateResponse(
                request=request,
                name="partials/task_edit_modal.html",
                context={
                    "request": request,
                    "task": task,
                    "categories": categories,
                    "error": str(e),
                },
            )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    if _is_htmx(request):
        dashboard_service = DashboardService(db)
        progress_data = dashboard_service.get_dashboard_data()
        instance = service.get_task_instance(task_id=task.id)

        response.headers["HX-Trigger"] = "taskUpdated"
        context = {
            "request": request,
            "task": task,
            "success_instance": instance,
            "inst": instance,
            "categories": categories,
            "oob_progress": True,
            **progress_data,
        }
        return templates.TemplateResponse(
            request=request,
            name="partials/task_edit_modal.html",
            context=context,
            headers={"HX-Trigger": "taskUpdated"},
        )

    return TaskOut.model_validate(task)


@router.post("/{id}/delete")
async def delete_task(
    id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Xóa task và các task instances liên quan.
    """
    service = TaskService(db)
    try:
        service.delete_task(task_id=id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    if _is_htmx(request):
        dashboard_service = DashboardService(db)
        progress_data = dashboard_service.get_dashboard_data()

        context = {
            "request": request,
            "oob": True,
            **progress_data,
        }
        return templates.TemplateResponse(
            request=request,
            name="partials/progress.html",
            context=context,
        )

    return {"success": True, "message": f"Task #{id} đã được xóa thành công."}
