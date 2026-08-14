# WorkoutTracker API

REST API for managing exercises and user workout plans with JWT authentication.

## Tech stack
- FastAPI
- SQLite (relational database)
- SQLAlchemy ORM
- Pytest for unit/integration tests

## Setup
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run API
```bash
uvicorn app.main:app --reload
```

OpenAPI docs and examples are available at:
- `/docs` (Swagger UI)
- `/openapi.json`

## Seed exercise data
```bash
python -m app.seed_exercises
```

## Main endpoints
- `POST /auth/signup`
- `POST /auth/login`
- `POST /auth/logout`
- `GET /exercises`
- `POST /workouts`
- `GET /workouts?status=pending|active|completed`
- `PUT /workouts/{workout_id}`
- `DELETE /workouts/{workout_id}`
- `GET /workouts/reports/progress`

## Example create workout request
```json
{
  "name": "Upper Body Blast",
  "scheduled_at": "2026-09-01T18:00:00Z",
  "comments": "Increase bench weight this week",
  "exercises": [
    { "exercise_id": 1, "repetitions": 10, "sets": 3, "weight": 60.0 }
  ]
}
```

## Run tests
```bash
pytest
```
