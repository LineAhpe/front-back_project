# PN Calorie Calculator Backend (Flask + Postgres)

Backend под **Тема 11. Калькулятор калорийности парентерального питания**.

Формулы:
- Декстроза: `kcal = g * 3.4`
- Аминокислоты: `kcal = g * 4`
- Липиды: `kcal = ml * K` (K задаётся для эмульсии в справочнике)
- Итог: `kcal_total = kcal_dex + kcal_aa + kcal_lip`

## Роли (вариант A «Назначение и контроль»)
- **doctor**: создаёт пациента, формирует суточное назначение (план), утверждает/закрывает.
- **nurse**: отмечает факт введения (administrations).
- **patient**: читает только «короткий» статус/итоги (endpoint `patient-view`).
- **admin**: управляет пользователями и всем остальным.

## Запуск (Docker Compose)

```bash
docker compose up --build
```

- API: `http://localhost:8000`
- Postgres: `localhost:5432`

При старте API выполняется `flask db upgrade` (миграции).


## OpenAPI (Swagger) — русская документация

- Swagger UI: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

## Тестовый фронтэнд (для ручной проверки API)

Открой в браузере:
- UI: `http://localhost:8000/ui`

Это простая панель без прод-дизайна: логин, сохранение JWT, выбор эндпойнта, подстановка примеров, отправка запроса и просмотр ответа.


## Авторизация
По умолчанию используется **JWT** (Bearer token).

### 1) Создать первого админа (один раз)
Если в БД ещё нет ни одного admin:

```bash
curl -s -X POST http://localhost:8000/auth/bootstrap-admin \
  -H "Content-Type: application/json" \
  -d '{"full_name":"Admin","email":"admin@example.com","password":"admin123"}' | jq
```

### 2) Логин
```bash
TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@example.com","password":"admin123"}' | jq -r .access_token)
echo $TOKEN
```

Дальше используем:
`-H "Authorization: Bearer $TOKEN"`

### Dev-упрощение (опционально)
Если `ALLOW_DEV_HEADER_AUTH=1`, можно вместо JWT передавать:
`X-User-Id: <id>`  
(удобно для быстрых тестов без логина).

## Пример сценария: admin → doctor/nurse → пациент → план → факт → summary

### 1) Создать doctor и nurse (admin)
```bash
curl -s -X POST http://localhost:8000/users \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"full_name":"Dr. House","email":"house@example.com","password":"house123","role":"doctor"}' | jq

curl -s -X POST http://localhost:8000/users \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"full_name":"Nurse Joy","email":"joy@example.com","password":"joy123","role":"nurse"}' | jq
```

### 2) Логин под doctor / nurse
```bash
DOC_TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"house@example.com","password":"house123"}' | jq -r .access_token)

NURSE_TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"joy@example.com","password":"joy123"}' | jq -r .access_token)
```

### 3) Добавить липидную эмульсию (doctor)
```bash
curl -s -X POST http://localhost:8000/pn/lipid-emulsions \
  -H "Authorization: Bearer $DOC_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Example Lipid 20%","kcal_per_ml":2.0}' | jq
```

### 4) Создать пациента (doctor)
```bash
curl -s -X POST http://localhost:8000/patients \
  -H "Authorization: Bearer $DOC_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"full_name":"John Doe","dob":"1980-01-01"}' | jq
```

> При создании пациента doctor автоматически линкуется к пациенту (relation=doctor).

### 5) Привязать медсестру к пациенту (doctor)
```bash
curl -s -X POST http://localhost:8000/patients/1/links \
  -H "Authorization: Bearer $DOC_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"user_id":3,"relation":"nurse"}' | jq
```

### 6) Создать суточное назначение ПП (план) (doctor)
```bash
curl -s -X POST http://localhost:8000/pn/orders \
  -H "Authorization: Bearer $DOC_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "patient_id": 1,
    "day": "2026-01-13",
    "components": [
      {"type":"dextrose","grams":200},
      {"type":"amino_acids","grams":80},
      {"type":"lipids","ml":250, "lipid_emulsion_id": 1}
    ]
  }' | jq
```

### 7) Утвердить назначение (doctor)
```bash
curl -s -X POST http://localhost:8000/pn/orders/1/approve \
  -H "Authorization: Bearer $DOC_TOKEN" | jq
```

### 8) Отметить факт введения (nurse)
```bash
curl -s -X POST http://localhost:8000/pn/orders/1/administrations \
  -H "Authorization: Bearer $NURSE_TOKEN" \
  -H "Content-Type: application/json" \
  -d '[
    {"type":"dextrose","grams":180, "note":"частично"},
    {"type":"amino_acids","grams":80},
    {"type":"lipids","ml":200, "lipid_emulsion_id": 1}
  ]' | jq
```

### 9) Сводка «план vs факт» (doctor)
```bash
curl -s http://localhost:8000/pn/orders/1/summary \
  -H "Authorization: Bearer $DOC_TOKEN" | jq
```

### 10) «Пациентский» просмотр (коротко)
```bash
curl -s http://localhost:8000/pn/orders/1/patient-view \
  -H "Authorization: Bearer $DOC_TOKEN" | jq
```

---

## UML (БД)

Ниже PlantUML-описание схемы БД (можно вставить в любой PlantUML renderer).

```plantuml
@startuml
hide circle
skinparam linetype ortho
skinparam shadowing false

entity "users" as users {
  * id : int <<PK>>
  --
  full_name : text
  email : text <<UNIQUE>>
  password_hash : text
  role : text  // admin|doctor|nurse|patient
  telegram_chat_id : text <<INDEX>>
  is_active : bool
  created_at : timestamptz
}

entity "patients" as patients {
  * id : int <<PK>>
  --
  full_name : text
  dob : date
  created_at : timestamptz
}

entity "patient_user_links" as links {
  * id : int <<PK>>
  --
  patient_id : int <<FK>>
  user_id : int <<FK>>
  relation : text // doctor|nurse|patient
  created_at : timestamptz
  --
  UNIQUE(patient_id, user_id, relation)
}

entity "lipid_emulsions" as emulsions {
  * id : int <<PK>>
  --
  name : text <<UNIQUE>>
  kcal_per_ml : numeric
  is_active : bool
  created_at : timestamptz
}

entity "pn_orders" as orders {
  * id : int <<PK>>
  --
  patient_id : int <<FK>>
  day : date
  status : text // draft|approved|cancelled|completed
  notes : text
  created_by_user_id : int <<FK>>
  created_at : timestamptz
  approved_at : timestamptz
  completed_at : timestamptz
  --
  UNIQUE(patient_id, day)
}

entity "pn_order_components" as plan_items {
  * id : int <<PK>>
  --
  order_id : int <<FK>>
  type : text // dextrose|amino_acids|lipids
  grams : numeric  // для dextrose/amino_acids
  ml : numeric     // для lipids
  lipid_emulsion_id : int <<FK>>
  kcal_per_ml_override : numeric
}

entity "pn_administrations" as facts {
  * id : int <<PK>>
  --
  order_id : int <<FK>>
  type : text
  grams : numeric
  ml : numeric
  lipid_emulsion_id : int <<FK>>
  kcal_per_ml_override : numeric
  rate_ml_per_h : numeric
  note : text
  created_by_user_id : int <<FK>>
  created_at : timestamptz
}

entity "telegram_bind_tokens" as tbt {
  * id : int <<PK>>
  --
  patient_id : int <<FK>>
  token : text <<UNIQUE>>
  created_by_user_id : int <<FK>>
  created_at : timestamptz
  expires_at : timestamptz
  used_at : timestamptz
  used_by_user_id : int <<FK>>
  used_telegram_chat_id : text
  used_telegram_user_id : text
}

entity "audit_logs" as audit {
  * id : int <<PK>>
  --
  actor_user_id : int <<FK>>
  action : text
  entity_type : text
  entity_id : int
  meta_json : json
  created_at : timestamptz
}

' Relationships
users ||--o{ links : "user_id"
patients ||--o{ links : "patient_id"

patients ||--o{ orders : "patient_id"
users ||--o{ orders : "created_by_user_id"

orders ||--o{ plan_items : "order_id"
orders ||--o{ facts : "order_id"

emulsions ||--o{ plan_items : "lipid_emulsion_id"
emulsions ||--o{ facts : "lipid_emulsion_id"

users ||--o{ facts : "created_by_user_id"

patients ||--o{ tbt : "patient_id"
users ||--o{ tbt : "created_by_user_id"
users ||--o{ tbt : "used_by_user_id"

users ||--o{ audit : "actor_user_id"

@enduml
```


## Примечания по дальнейшему развитию
- Можно добавить “шаблоны” назначений ПП, версии формул и полноценный аудит изменения сущностей.
- Для Telegram-бота: хранить `telegram_chat_id` у пользователя роли patient и выдавать пациенту только `patient-view`.

### Troubleshooting
- Если при старте миграций Alembic ругается на отсутствующий `migrations/alembic.ini` — проверь, что файл есть (в этом архиве он добавлен).

### Привязка Telegram к пациенту

Чтобы связать карточку пациента с Telegram (для будущего бота):
- `POST /patients/{patient_id}/bind-telegram` (doctor/admin)
  - ищет `user(role=patient)` по `telegram_chat_id`, либо создаёт автоматически
  - создаёт `patient_user_links` с `relation=patient`

Пример:
```bash
curl -s -X POST http://localhost:8000/patients/1/bind-telegram \
  -H "Authorization: Bearer $DOC_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"telegram_chat_id":"123456789"}' | jq
```


## Telegram-бот (интеграция)

В этой версии добавлен **правильный** поток привязки Telegram к карточке пациента через **одноразовый инвайт-токен**.

### 1) Врач/админ создаёт инвайт для пациента
`POST /patients/{patient_id}/telegram-invite`

Возвращает `token` и `expires_at`. Этот token пациент должен передать боту (обычно через `/start <token>`).

Пример:
```bash
curl -s -X POST http://localhost:8000/patients/1/telegram-invite \
  -H "Authorization: Bearer $DOC_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"ttl_minutes":1440}' | jq
```

### 2) Бот “потребляет” token и привязывает chat_id
`POST /telegram/bind` (только для бота)

Требует заголовок `X-Bot-Secret: <TELEGRAM_BOT_SECRET>`.

Пример:
```bash
curl -s -X POST http://localhost:8000/telegram/bind \
  -H "X-Bot-Secret: dev-bot-secret" \
  -H "Content-Type: application/json" \
  -d '{"token":"<TOKEN>","telegram_chat_id":"123456789","telegram_user_id":"111","username":"john"}' | jq
```

Сервер:
- проверяет token (существует, не истёк, не использован)
- создаёт/переиспользует `user(role=patient)` для `telegram_chat_id`
- создаёт связь `patient_user_links(relation=patient)`
- помечает token использованным

### 3) Бот получает информацию “кто я”
`GET /telegram/me?telegram_chat_id=...` (только для бота)

```bash
curl -s "http://localhost:8000/telegram/me?telegram_chat_id=123456789" \
  -H "X-Bot-Secret: dev-bot-secret" | jq
```


### 4) Бот получает patient-safe статус и калорийность на выбранный день
`GET /telegram/status?telegram_chat_id=...&day=YYYY-MM-DD`

Возвращает список привязанных пациентов и данные для отображения пациенту:
- статус назначения (draft/approved/completed/cancelled или `no_order`)
- калорийность ПП (план/факт) + разница + процент выполнения

```bash
curl -s "http://localhost:8000/telegram/status?telegram_chat_id=123456789&day=2026-01-13" \
  -H "X-Bot-Secret: dev-bot-secret" | jq
```


### Переменные окружения
- `TELEGRAM_BOT_SECRET` — общий секрет для запросов от бота (обязателен)
- `TELEGRAM_BOT_NAME` — опционально (на будущее для формирования deep-link)


## Удобные эндпойнты для медсестры (без order_id)

- `GET /pn/patients/{patient_id}/orders/today?day=YYYY-MM-DD` — получить назначение на день (по умолчанию сегодня)
- `POST /pn/patients/{patient_id}/administrations?day=YYYY-MM-DD` — добавить факт введения по пациенту и дню

Оба эндпойнта используют существующую логику и помогают мобильному интерфейсу не хранить/не искать `order_id`.
