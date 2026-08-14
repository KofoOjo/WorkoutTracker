from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.seed_exercises import seed

SQLALCHEMY_DATABASE_URL = "sqlite:///./test_workout_tracker.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    db = TestingSessionLocal()
    try:
        seed(db)
    finally:
        db.close()
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    return TestClient(app)


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + token}


def create_user_and_token(client: TestClient, email: str) -> str:
    response = client.post(
        "/auth/signup", json={"email": email, "password": "StrongPass123"}
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_workout_requires_authentication(client: TestClient):
    response = client.get("/workouts")
    assert response.status_code == 403


def test_user_can_create_list_and_report_workouts(client: TestClient):
    token = create_user_and_token(client, "one@example.com")
    exercise_id = client.get("/exercises").json()[0]["id"]
    scheduled_at = (datetime.now(UTC) - timedelta(days=1)).isoformat()

    created = client.post(
        "/workouts",
        headers=auth_header(token),
        json={
            "name": "Leg Day",
            "scheduled_at": scheduled_at,
            "comments": "First session",
            "exercises": [
                {"exercise_id": exercise_id, "repetitions": 10, "sets": 3, "weight": 50}
            ],
        },
    )
    assert created.status_code == 201

    listed = client.get("/workouts", headers=auth_header(token))
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["name"] == "Leg Day"

    report = client.get("/workouts/reports/progress", headers=auth_header(token))
    assert report.status_code == 200
    assert report.json()["completed_workouts"] == 1
    assert report.json()["total_sets"] == 3
    assert report.json()["total_repetitions"] == 30
    assert report.json()["total_volume"] == 1500


def test_users_cannot_access_other_users_workouts(client: TestClient):
    token_one = create_user_and_token(client, "owner@example.com")
    token_two = create_user_and_token(client, "other@example.com")
    exercise_id = client.get("/exercises").json()[0]["id"]
    scheduled_at = datetime.now(UTC).isoformat()

    created = client.post(
        "/workouts",
        headers=auth_header(token_one),
        json={
            "name": "Private Plan",
            "scheduled_at": scheduled_at,
            "comments": "owner only",
            "exercises": [
                {"exercise_id": exercise_id, "repetitions": 8, "sets": 4, "weight": 40}
            ],
        },
    )
    workout_id = created.json()["id"]

    update_attempt = client.put(
        f"/workouts/{workout_id}", headers=auth_header(token_two), json={"comments": "hack"}
    )
    assert update_attempt.status_code == 404

    delete_attempt = client.delete(f"/workouts/{workout_id}", headers=auth_header(token_two))
    assert delete_attempt.status_code == 404

    owner_list = client.get("/workouts", headers=auth_header(token_one))
    assert len(owner_list.json()) == 1


def test_logout_revokes_token(client: TestClient):
    token = create_user_and_token(client, "logout@example.com")

    logout = client.post("/auth/logout", headers=auth_header(token))
    assert logout.status_code == 204

    blocked = client.get("/workouts", headers=auth_header(token))
    assert blocked.status_code == 401
