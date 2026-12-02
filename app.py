from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

import schemas
from db import get_db
from models import Category, Currency, Record, User
from security import (
    create_access_token,
    get_current_user,
    hash_password,
    roles_required,
    verify_password,
)

app = FastAPI(title="Expense Tracker API")

DEFAULT_CURRENCY_CODE = "UAH"

ERROR_NAMES = {
    400: "invalid_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
}


def error_response(status_code: int, error: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": error, "message": message},
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request, exc):
    error = ERROR_NAMES.get(exc.status_code, "error")
    return error_response(exc.status_code, error, str(exc.detail))


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    parts = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err["loc"] if p not in ("body", "query", "path"))
        parts.append(f"{loc}: {err['msg']}" if loc else err["msg"])
    return error_response(400, "invalid_request", "; ".join(parts))


@app.exception_handler(IntegrityError)
async def integrity_exception_handler(request, exc):
    return error_response(
        409, "conflict", "Operation violates a database constraint (e.g. object is still in use)"
    )


def get_or_404(db: Session, model, item_id: int, label: str):
    item = db.get(model, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"{label} with id {item_id} not found")
    return item


def get_currency_by_code(db: Session, code: str) -> Currency:
    currency = db.scalar(select(Currency).where(Currency.code == code))
    if currency is None:
        raise HTTPException(status_code=404, detail=f"Currency with code {code} not found")
    return currency


def get_record_for(db: Session, record_id: int, me: User) -> Record:
    """user бачить лише свої записи, чужі -> 404."""
    record = get_or_404(db, Record, record_id, "Record")
    if me.role == "user" and record.user_id != me.id:
        raise HTTPException(status_code=404, detail=f"Record with id {record_id} not found")
    return record


def user_out(user: User) -> schemas.UserOut:
    return schemas.UserOut(
        id=user.id,
        username=user.username,
        name=user.name,
        role=user.role,
        default_currency_id=user.default_currency_id,
        default_currency=user.default_currency.code,
    )


def record_out(record: Record) -> schemas.RecordOut:
    return schemas.RecordOut(
        id=record.id,
        user_id=record.user_id,
        category_id=record.category_id,
        currency_id=record.currency_id,
        currency=record.currency.code,
        amount=record.amount,
        created_at=record.created_at,
    )


@app.get("/healthz/live")
def live():
    return {"status": "alive", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/healthz/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(select(1))
    except Exception:
        return error_response(503, "unavailable", "Database is not reachable")
    return {"status": "ready"}


@app.post("/register", status_code=201, response_model=schemas.UserOut)
def register(body: schemas.RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User.id).where(User.username == body.username)):
        raise HTTPException(status_code=409, detail=f"Username {body.username} already taken")
    currency = get_currency_by_code(db, body.default_currency or DEFAULT_CURRENCY_CODE)
    user = User(
        name=body.username,
        username=body.username,
        password_hash=hash_password(body.password),
        default_currency_id=currency.id,
        role="user",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user_out(user)


@app.post("/login", response_model=schemas.TokenOut)
def login(body: schemas.LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return schemas.TokenOut(access_token=create_access_token(user))


@app.get("/currency", response_model=list[schemas.CurrencyOut])
def list_currencies(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return db.scalars(select(Currency).order_by(Currency.id)).all()


@app.get("/currency/{currency_id}", response_model=schemas.CurrencyOut)
def get_currency(
    currency_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return get_or_404(db, Currency, currency_id, "Currency")


@app.post("/currency", status_code=201, response_model=schemas.CurrencyOut)
def create_currency(
    body: schemas.CurrencyCreate,
    db: Session = Depends(get_db),
    _: User = Depends(roles_required("admin")),
):
    exists = db.scalar(select(Currency.id).where(Currency.code == body.code))
    if exists is not None:
        raise HTTPException(status_code=409, detail=f"Currency {body.code} already exists")

    currency = Currency(code=body.code, rate=body.rate)
    db.add(currency)
    db.commit()
    db.refresh(currency)
    return currency


@app.delete("/currency/{currency_id}", status_code=204)
def delete_currency(
    currency_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(roles_required("admin")),
):
    currency = get_or_404(db, Currency, currency_id, "Currency")
    db.delete(currency)
    db.commit()
    return Response(status_code=204)


@app.get("/users", response_model=list[schemas.UserOut])
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(roles_required("auditor", "admin")),
):
    users = db.scalars(select(User).order_by(User.id)).all()
    return [user_out(u) for u in users]


@app.get("/user/{user_id}", response_model=schemas.UserOut)
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_user),
):
    if me.role == "user" and me.id != user_id:
        raise HTTPException(status_code=404, detail=f"User with id {user_id} not found")
    return user_out(get_or_404(db, User, user_id, "User"))


@app.patch("/user/{user_id}/role", response_model=schemas.UserOut)
def set_role(
    user_id: int,
    body: schemas.RoleUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(roles_required("admin")),
):
    user = get_or_404(db, User, user_id, "User")
    user.role = body.role
    db.commit()
    db.refresh(user)
    return user_out(user)


@app.delete("/user/{user_id}", status_code=204)
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(roles_required("admin")),
):
    user = get_or_404(db, User, user_id, "User")
    db.delete(user)
    db.commit()
    return Response(status_code=204)


@app.get("/category", response_model=list[schemas.CategoryOut])
def list_categories(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_user),
):
    query = select(Category).order_by(Category.id)
    if me.role == "user":
        # глобальні + власні
        query = query.where(or_(Category.owner_id.is_(None), Category.owner_id == me.id))
    return db.scalars(query).all()


@app.post("/category/global", status_code=201, response_model=schemas.CategoryOut)
def create_global_category(
    body: schemas.CategoryCreate,
    db: Session = Depends(get_db),
    _: User = Depends(roles_required("admin")),
):
    category = Category(name=body.name, owner_id=None)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@app.post("/category", status_code=201, response_model=schemas.CategoryOut)
def create_category(
    body: schemas.CategoryCreate,
    db: Session = Depends(get_db),
    me: User = Depends(roles_required("user", "admin")),
):
    category = Category(name=body.name, owner_id=me.id)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@app.delete("/category/{category_id}", status_code=204)
def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(roles_required("admin")),
):
    category = get_or_404(db, Category, category_id, "Category")
    db.delete(category)
    db.commit()
    return Response(status_code=204)



@app.post("/record", status_code=201, response_model=schemas.RecordOut)
def create_record(
    body: schemas.RecordCreate,
    db: Session = Depends(get_db),
    me: User = Depends(roles_required("user", "admin")),
):
    if me.role == "user" and body.user_id != me.id:
        raise HTTPException(status_code=404, detail=f"User with id {body.user_id} not found")

    user = get_or_404(db, User, body.user_id, "User")
    category = get_or_404(db, Category, body.category_id, "Category")
    if me.role == "user" and category.owner_id not in (None, me.id):
        raise HTTPException(status_code=404, detail=f"Category with id {body.category_id} not found")

    if body.currency is not None:
        currency = get_currency_by_code(db, body.currency)
    else:
        currency = user.default_currency

    dto = schemas.RecordDTO(
        user_id=body.user_id,
        category_id=body.category_id,
        currency_id=currency.id,
        amount=body.amount,
    )

    record = Record(**dto.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record_out(record)


@app.get("/record/{record_id}", response_model=schemas.RecordOut)
def get_record(
    record_id: int,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_user),
):
    return record_out(get_record_for(db, record_id, me))


@app.delete("/record/{record_id}", status_code=204)
def delete_record(
    record_id: int,
    db: Session = Depends(get_db),
    me: User = Depends(roles_required("user", "admin")),
):
    record = get_record_for(db, record_id, me)
    db.delete(record)
    db.commit()
    return Response(status_code=204)


@app.get("/record", response_model=list[schemas.RecordOut])
def list_records(
    user_id: int | None = None,
    category_id: int | None = None,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_user),
):
    if user_id is None and category_id is None:
        raise HTTPException(
            status_code=400,
            detail="At least one query parameter ('user_id' or 'category_id') is required for filtration",
        )

    if me.role == "user":
        if user_id is not None and user_id != me.id:
            raise HTTPException(status_code=404, detail=f"User with id {user_id} not found")
        user_id = me.id

    query = select(Record).order_by(Record.id)
    if user_id is not None:
        query = query.where(Record.user_id == user_id)
    if category_id is not None:
        query = query.where(Record.category_id == category_id)
    return [record_out(r) for r in db.scalars(query).all()]