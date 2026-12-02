from sqlalchemy import select
from db import SessionLocal
from models import Currency, User
from security import hash_password

with SessionLocal() as db:
    uah = db.scalar(select(Currency).where(Currency.code == "UAH"))
    db.add(User(name="admin", username="admin", password_hash=hash_password("ChangeMe123!"),
                role="admin", default_currency_id=uah.id))
    db.commit()