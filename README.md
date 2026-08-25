# LuckyDrop Backend

FastAPI backend starter for the LuckyDrop MVP.

## Run locally on Windows

```cmd
cd path\to\luckydrop-backend
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```

Open:
- API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health (also available at `/api/health`)

## Main endpoints

- `GET /health` or `GET /api/health`
- `GET /api/prizes`
- `GET /api/prizes/{prize_id}`
- `POST /api/entries`
- `GET /api/entries`

Example POST body:

```json
{
  "prize_id": 1,
  "quantity": 3
}
```

## Database configuration

`DATABASE_URL` is loaded from the environment (or the ignored local `.env` file). SQLite remains supported:

```env
DATABASE_URL=sqlite:///./luckydrop.db
```

For PostgreSQL with the installed psycopg 3 driver:

```env
DATABASE_URL=postgresql+psycopg://USERNAME:PASSWORD@HOST:5432/DATABASE?sslmode=require
```

URL-encode special characters in credentials. Legacy provider URLs beginning with `postgres://` or `postgresql://` are normalized to the psycopg 3 dialect automatically.

## Schema migrations

Alembic owns schema changes. Apply pending migrations before starting the API:

```cmd
python -m alembic upgrade head
```

For the existing local SQLite file that already has all current tables, back it up and mark the baseline once instead of running the table-creation migration:

```cmd
python -m alembic stamp 20260824_0001
```

Do not stamp a new empty database; use `upgrade head` so Alembic creates and validates the complete schema. Future model changes should be added as new revisions rather than through startup-time DDL.

## Prize images

Create a public Supabase Storage bucket (the default name is `prize-images`) and set `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, and `SUPABASE_STORAGE_BUCKET` in the backend environment. Admins can upload JPG, PNG, or WebP prize images up to 5 MB. The API verifies each file and uploads it directly from memory to Supabase Storage; Render's filesystem is not used for permanent storage.

The Supabase secret key belongs only in the backend environment and must never be configured in Vite or Vercel. The bucket must be public so stored image URLs can render on public LuckyDrop pages. Existing prizes without an image continue to use the built-in fallback artwork.
