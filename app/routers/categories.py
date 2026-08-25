from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import Category, Task
from app.schemas.category import CategoryCreate, CategoryOut, CategoryUpdate
from app.services.dashboard_service import DashboardService

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

router = APIRouter(prefix="/categories", tags=["Categories"])


def _is_htmx(request: Request) -> bool:
    return (
        request.headers.get("HX-Request") == "true" or request.headers.get("hx-request") == "true"
    )


@router.get("", response_model=list[CategoryOut])
async def list_categories(db: Session = Depends(get_db)):
    """
    Lấy danh sách tất cả các danh mục.
    """
    return db.query(Category).order_by(Category.name).all()


@router.get("/manager")
async def get_category_manager(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Trả về modal quản lý danh mục (HTMX partial).
    """
    dashboard_service = DashboardService(db)
    dashboard_data = dashboard_service.get_dashboard_data()

    return templates.TemplateResponse(
        request=request,
        name="partials/category_manage_modal.html",
        context={
            "request": request,
            "categories_with_count": dashboard_data["categories_with_count"],
        },
    )


@router.get("/{category_id}/edit")
async def get_edit_category_form(
    category_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Trả về form chỉnh sửa danh mục (HTMX partial).
    """
    cat = db.query(Category).filter_by(id=category_id).first()
    if not cat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Danh mục #{category_id} không tồn tại.",
        )

    return templates.TemplateResponse(
        request=request,
        name="partials/category_edit_modal.html",
        context={
            "request": request,
            "category": cat,
        },
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_category(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Tạo danh mục mới. Hỗ trợ cả JSON body (API) và Form Data (HTMX).
    """
    content_type = request.headers.get("content-type", "")

    if "application/json" in content_type:
        try:
            body = await request.json()
            cat_data = CategoryCreate(**body)
        except ValidationError as ve:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=jsonable_encoder(ve.errors()),
            )

        existing = (
            db.query(Category).filter(func.lower(Category.name) == cat_data.name.lower()).first()
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Danh mục '{cat_data.name}' đã tồn tại.",
            )

        new_cat = Category(
            name=cat_data.name,
            icon=cat_data.icon or "folder",
            color=cat_data.color or "emerald",
        )
        db.add(new_cat)
        db.commit()
        db.refresh(new_cat)
        return CategoryOut.model_validate(new_cat)

    # Handle Form Data (HTMX)
    form = await request.form()
    raw_name = str(form.get("name", "")).strip()
    raw_icon = str(form.get("icon", "folder")).strip()
    raw_color = str(form.get("color", "emerald")).strip()

    try:
        cat_data = CategoryCreate(name=raw_name, icon=raw_icon, color=raw_color)
    except (ValidationError, ValueError) as err:
        err_msg = str(err)
        if isinstance(err, ValidationError):
            err_msg = err.errors()[0]["msg"] if err.errors() else "Dữ liệu không hợp lệ."
            if "Value error, " in err_msg:
                err_msg = err_msg.replace("Value error, ", "")

        if _is_htmx(request):
            return templates.TemplateResponse(
                request=request,
                name="partials/category_create_modal.html",
                context={
                    "request": request,
                    "error": err_msg,
                    "form_data": form,
                },
            )
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=err_msg)

    # Check duplicate
    existing = db.query(Category).filter(func.lower(Category.name) == cat_data.name.lower()).first()
    if existing:
        err_msg = f"Danh mục '{cat_data.name}' đã tồn tại."
        if _is_htmx(request):
            return templates.TemplateResponse(
                request=request,
                name="partials/category_create_modal.html",
                context={
                    "request": request,
                    "error": err_msg,
                    "form_data": form,
                },
            )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err_msg)

    new_cat = Category(
        name=cat_data.name,
        icon=cat_data.icon,
        color=cat_data.color,
    )
    db.add(new_cat)
    db.commit()
    db.refresh(new_cat)

    if _is_htmx(request):
        dashboard_service = DashboardService(db)
        dashboard_data = dashboard_service.get_dashboard_data()

        return templates.TemplateResponse(
            request=request,
            name="partials/category_create_modal.html",
            context={
                "request": request,
                "success_category": new_cat,
                "categories_with_count": dashboard_data["categories_with_count"],
            },
            headers={"HX-Trigger": "categoryCreated"},
        )

    return CategoryOut.model_validate(new_cat)


@router.post("/{category_id}/update")
@router.put("/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: int,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Cập nhật thông tin danh mục. Hỗ trợ cả JSON body (API) và Form Data (HTMX).
    """
    cat = db.query(Category).filter_by(id=category_id).first()
    if not cat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Danh mục #{category_id} không tồn tại.",
        )

    content_type = request.headers.get("content-type", "")

    if "application/json" in content_type:
        try:
            body = await request.json()
            cat_data = CategoryUpdate(**body)
        except ValidationError as ve:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=jsonable_encoder(ve.errors()),
            )

        if cat_data.name is not None:
            existing = (
                db.query(Category)
                .filter(
                    func.lower(Category.name) == cat_data.name.lower(),
                    Category.id != category_id,
                )
                .first()
            )
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Danh mục '{cat_data.name}' đã tồn tại.",
                )
            cat.name = cat_data.name

        if cat_data.icon is not None:
            cat.icon = cat_data.icon
        if cat_data.color is not None:
            cat.color = cat_data.color

        db.commit()
        db.refresh(cat)
        return CategoryOut.model_validate(cat)

    # Handle Form Data (HTMX)
    form = await request.form()
    raw_name = str(form.get("name", "")).strip()
    raw_icon = str(form.get("icon", cat.icon or "folder")).strip()
    raw_color = str(form.get("color", cat.color or "emerald")).strip()

    try:
        cat_data = CategoryUpdate(name=raw_name, icon=raw_icon, color=raw_color)
    except (ValidationError, ValueError) as err:
        err_msg = str(err)
        if isinstance(err, ValidationError):
            err_msg = err.errors()[0]["msg"] if err.errors() else "Dữ liệu không hợp lệ."
            if "Value error, " in err_msg:
                err_msg = err_msg.replace("Value error, ", "")

        if _is_htmx(request):
            return templates.TemplateResponse(
                request=request,
                name="partials/category_edit_modal.html",
                context={
                    "request": request,
                    "category": cat,
                    "error": err_msg,
                    "form_data": form,
                },
            )
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=err_msg)

    # Check duplicate
    if cat_data.name:
        existing = (
            db.query(Category)
            .filter(
                func.lower(Category.name) == cat_data.name.lower(),
                Category.id != category_id,
            )
            .first()
        )
        if existing:
            err_msg = f"Danh mục '{cat_data.name}' đã tồn tại."
            if _is_htmx(request):
                return templates.TemplateResponse(
                    request=request,
                    name="partials/category_edit_modal.html",
                    context={
                        "request": request,
                        "category": cat,
                        "error": err_msg,
                        "form_data": form,
                    },
                )
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err_msg)
        cat.name = cat_data.name

    if cat_data.icon:
        cat.icon = cat_data.icon
    if cat_data.color:
        cat.color = cat_data.color

    db.commit()
    db.refresh(cat)

    if _is_htmx(request):
        dashboard_service = DashboardService(db)
        dashboard_data = dashboard_service.get_dashboard_data()

        return templates.TemplateResponse(
            request=request,
            name="partials/category_edit_modal.html",
            context={
                "request": request,
                "category": cat,
                "success_category": cat,
                "categories_with_count": dashboard_data["categories_with_count"],
            },
            headers={"HX-Trigger": "categoryUpdated"},
        )

    return CategoryOut.model_validate(cat)


@router.post("/{category_id}/delete", status_code=status.HTTP_200_OK)
@router.delete("/{category_id}", status_code=status.HTTP_200_OK)
async def delete_category(
    category_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Xóa một danh mục. Các task thuộc danh mục sẽ chuyển về category_id = None.
    """
    cat = db.query(Category).filter_by(id=category_id).first()
    if not cat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Danh mục #{category_id} không tồn tại.",
        )

    # Set category_id = None for all tasks in this category to prevent data loss
    db.query(Task).filter(Task.category_id == category_id).update({"category_id": None})
    db.delete(cat)
    db.commit()

    if _is_htmx(request):
        dashboard_service = DashboardService(db)
        dashboard_data = dashboard_service.get_dashboard_data()

        is_from_manager = "manage" in request.headers.get("HX-Target", "") or "manage" in str(
            request.url
        )

        if is_from_manager:
            return templates.TemplateResponse(
                request=request,
                name="partials/category_manage_modal.html",
                context={
                    "request": request,
                    "categories_with_count": dashboard_data["categories_with_count"],
                    "deleted_category_id": category_id,
                },
                headers={"HX-Trigger": "categoryDeleted"},
            )

        return templates.TemplateResponse(
            request=request,
            name="partials/sidebar_categories.html",
            context={
                "request": request,
                "categories_with_count": dashboard_data["categories_with_count"],
                "selected_category_id": None,
            },
            headers={"HX-Trigger": "categoryDeleted"},
        )

    return {"status": "deleted", "category_id": category_id}
