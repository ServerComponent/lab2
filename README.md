# Лабораторна робота №3: RESTful API обліку витрат (PostgreSQL, ORM, міграції)

КПІ ім. Ігоря Сікорського, «Технології розроблення серверних компонентів».

Застосунок із ЛР №2 перетворено з in-memory на персистентний бекенд: дані зберігаються в PostgreSQL і переживають перезапуск.

**Стек:** FastAPI, SQLAlchemy 2 (ORM), PostgreSQL 16, Alembic, Pydantic v2, Docker Compose.

## Розрахунок варіанта індивідуального завдання

Номер залікової книжки відсутній, тому замість нього використано порядковий номер студента у списку групи.

```
N = 21
V = (N % 3) + 1 = (21 % 3) + 1 = 0 + 1 = 1
```

**Варіант 1 — Валюти (Currency).**

### Індивідуальне завдання

- Створено окрему сутність `Currency(id, code, rate)`. Код валюти унікальний (3 великі латинські літери), `rate` — курс відносно базової валюти (UAH = 1).
- До користувача додано `default_currency_id` (зовнішній ключ на `currencies.id`).
- При створенні витрати (`POST /record`) користувач може передати код валюти в полі `currency`. Якщо валюту не вказано, застосовується валюта користувача за замовчуванням.
- При створенні користувача можна передати `default_currency` (код валюти). Якщо не передано, використовується `UAH`.
- Валюта зберігається в записі (`currency_id`), у відповіді повертається її код.
- Початкові валюти (UAH, USD, EUR) додаються міграцією.

## Сутності

| Сутність | Поля |
|---|---|
| Currency | `id`, `code`, `rate` |
| User | `id`, `name`, `default_currency_id` |
| Category | `id`, `name` |
| Record | `id`, `user_id`, `category_id`, `currency_id`, `created_at` (ISO-8601), `amount` (decimal) |

## Структура проєкту

```
.
├── app.py               # ендпоінти та обробники помилок
├── models.py            # ORM-моделі (SQLAlchemy)
├── schemas.py           # схеми валідації та DTO (Pydantic)
├── db.py                # підключення до БД, сесії
├── alembic.ini
├── alembic/             # міграції схеми БД
│   ├── env.py
│   └── versions/
│       └── 0001_initial_schema.py
├── Dockerfile
├── docker-compose.yaml  # застосунок + PostgreSQL
├── .env.example         # змінні середовища для підключення до БД
├── requirements.txt
├── bruno_collection/
└── README.md
```

## Встановлення та запуск

Потрібні Docker та Docker Compose.

```bash
cp .env.example .env
docker compose up --build
```

- Контейнер `db` — PostgreSQL 16, дані зберігаються у volume `pgdata`.
- Контейнер `app` стартує після того, як БД пройшла healthcheck, **автоматично застосовує міграції** (`alembic upgrade head`) і запускає сервер.

Сервер: `http://localhost:8000`, документація Swagger: `http://localhost:8000/docs`.

Змінні середовища (файл `.env`, шаблон — `.env.example`):

| Змінна | Призначення |
|---|---|
| `POSTGRES_USER` | користувач БД |
| `POSTGRES_PASSWORD` | пароль БД |
| `POSTGRES_DB` | назва БД |

Застосунок отримує рядок підключення зі змінної `DATABASE_URL`, яку збирає `docker-compose.yaml`.

Повне очищення даних (разом із volume):

```bash
docker compose down -v
```

## Міграції

Схема БД версіонується за допомогою Alembic. Файли міграцій лежать у `alembic/versions/` і зберігаються в Git.

```bash
# створити міграцію після зміни моделей
docker compose run --rm app alembic revision --autogenerate -m "опис"

# застосувати вручну
docker compose run --rm app alembic upgrade head

# відкотити останню міграцію
docker compose run --rm app alembic downgrade -1
```

Міграція `0001` створює таблиці `currencies`, `users`, `categories`, `records` та додає початкові валюти.

## ORM та зв'язки

- Усі моделі описані в `models.py` (SQLAlchemy 2, `Mapped`/`mapped_column`).
- `User.records` та `Category.records`: `cascade="all, delete-orphan"` і `ON DELETE CASCADE` на рівні БД. Видалення користувача або категорії видаляє пов'язані записи.
- `User.default_currency_id` та `Record.currency_id`: `ON DELETE RESTRICT`. Валюту, що використовується, видалити не можна (відповідь `409`).
- Грошові значення зберігаються як `Numeric`, а не `Float`, щоб уникнути похибок округлення.

## Маршрути

| Метод | Шлях | Опис | Успішний код |
|---|---|---|---|
| GET | `/currency` | Список валют | 200 |
| GET | `/currency/<currency_id>` | Валюта за id | 200 |
| POST | `/currency` | Створити валюту | 201 |
| DELETE | `/currency/<currency_id>` | Видалити валюту | 204 |
| GET | `/users` | Список користувачів | 200 |
| GET | `/user/<user_id>` | Користувач за id | 200 |
| POST | `/user` | Створити користувача | 201 |
| DELETE | `/user/<user_id>` | Видалити користувача | 204 |
| GET | `/category` | Список категорій | 200 |
| POST | `/category` | Створити категорію | 201 |
| DELETE | `/category/<category_id>` | Видалити категорію | 204 |
| POST | `/record` | Створити запис | 201 |
| GET | `/record/<record_id>` | Запис за id | 200 |
| DELETE | `/record/<record_id>` | Видалити запис | 204 |
| GET | `/record?user_id=X&category_id=Y` | Фільтрація записів | 200 |

### Приклади тіл запитів

```json
POST /currency    {"code": "PLN", "rate": 9.7}
POST /user        {"name": "Ivan"}
POST /user        {"name": "Anna", "default_currency": "USD"}
POST /category    {"name": "Food"}
POST /record      {"user_id": 1, "category_id": 1, "amount": 150.50}
POST /record      {"user_id": 1, "category_id": 1, "amount": 20.00, "currency": "EUR"}
```

Поле `default_currency` у `POST /user` та поле `currency` у `POST /record` необов'язкові.

### Приклад відповіді `POST /record`

```json
{
  "id": 1,
  "user_id": 1,
  "category_id": 1,
  "currency_id": 2,
  "currency": "USD",
  "amount": 150.5,
  "created_at": "2026-11-24T10:15:30.123456+00:00"
}
```

Поле `created_at` встановлюється сервером автоматично (UTC, ISO-8601).

### Фільтрація записів

`GET /record` приймає query-параметри `user_id` та `category_id`. Якщо передано обидва, повертаються записи, що задовольняють обидві умови. Якщо не передано жодного, сервіс повертає `400 Bad Request`:

```json
{
    "error": "invalid_request",
    "message": "At least one query parameter ('user_id' or 'category_id') is required for filtration"
}
```

## Валідація даних

Усі вхідні JSON перевіряються Pydantic-схемами (`schemas.py`):

| Поле | Правило |
|---|---|
| `name` (користувач, категорія) | рядок 1-100 символів, пробіли по краях обрізаються |
| `amount` | число більше 0, не більше 2 знаків після коми |
| `user_id`, `category_id` | ціле число більше 0 |
| `currency`, `default_currency`, `code` | 3 великі латинські літери (регістр нормалізується: `usd` стає `USD`) |
| `rate` | число більше 0, до 6 знаків після коми |

Між шаром ендпоінта та шаром БД дані проходять через DTO `RecordDTO`, який повторно перевіряє типи й значення перед записом.

## Обробка помилок

Усі помилки повертаються у форматі JSON:

```json
{"error": "<код помилки>", "message": "<опис>"}
```

| Код | Коли виникає |
|---|---|
| 400 | Невалідне тіло запиту (немає поля, порожнє `name`, `amount` не число або не додатний, некоректний формат коду валюти), невалідні query-параметри, відсутні параметри фільтрації |
| 404 | Об'єкт з указаним id не знайдено, неіснуючі `user_id`, `category_id` під час створення запису, невідомий код валюти |
| 409 | Валюта з таким кодом уже існує, або валюту неможливо видалити, бо вона використовується |

Стандартну відповідь FastAPI `422 Unprocessable Entity` замінено на `400 Bad Request` відповідно до технічного завдання.

## Прийняті рішення

- Під час видалення користувача або категорії всі пов'язані з ними записи видаляються каскадно.
- Id генеруються БД (послідовності PostgreSQL) і не використовуються повторно після видалення.
- `POST /record` з неіснуючим `user_id`, `category_id` або кодом валюти повертає `404`.
- Сума витрати зберігається в тій валюті, яку вказано в записі. Автоматична конвертація між валютами не виконується (за завданням валюта лише визначається для запису).
- Курс валюти (`rate`) задається відносно базової валюти UAH і зберігається для подальшого використання.
- Код валюти нормалізується до верхнього регістру перед валідацією.
- Дані зберігаються між перезапусками контейнерів (volume `pgdata`).

## Bruno-колекція

Колекція запитів лежить у `bruno_collection/` і зберігається в Git.

1. Запустіть застосунок (`docker compose up --build`).
2. Відкрийте Bruno → **Open Collection** → оберіть папку `bruno_collection/`.
3. Виберіть окруження **local** у правому верхньому куті.

Базовий URL винесено у змінну `baseUrl` (за замовчуванням `http://localhost:8000`). Щоб протестувати розгорнутий сервер, створіть нове окруження з іншим значенням `baseUrl` і виберіть його, а самі запити змінювати не потрібно.

Запити згруповано за папками `User`, `Category`, `Record`, `Currency` та `Errors` (негативні сценарії: 400, 404, 409).

Запити для індивідуального завдання (варіант 1):

| Запит | Що перевіряє | Очікуваний код |
|---|---|---|
| `Currency/List currencies` | список валют, початкові UAH/USD/EUR | 200 |
| `Currency/Get currency` | валюта за id | 200 |
| `Currency/Create currency` | створення валюти | 201 |
| `User/Create user with currency` | користувач із власною валютою за замовчуванням | 201 |
| `Record/Create record with currency` | запис із явно вказаною валютою | 201 |
| `Record/Create record` | запис без валюти, підставляється валюта користувача | 201 |
| `Errors/Record unknown currency` | невідомий код валюти | 404 |
| `Errors/Record bad currency code` | некоректний формат коду валюти | 400 |
| `Errors/Currency duplicate` | валюта з таким кодом уже існує | 409 |
| `Errors/Currency bad rate` | від'ємний курс | 400 |
| `Errors/User unknown default currency` | невідома валюта користувача за замовчуванням | 404 |

Перед повним прогоном колекції очистіть дані, щоб id збігалися, а валюта `PLN` не існувала:

```bash
docker compose down -v
docker compose up --build
```

Прогін колекції з командного рядка:

```bash
cd bruno_collection
npx @usebruno/cli run --env local -r
```