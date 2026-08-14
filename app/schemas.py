from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SignUpRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)

    model_config = ConfigDict(
        json_schema_extra={"example": {"email": "athlete@example.com", "password": "StrongPass123"}}
    )


class LoginRequest(SignUpRequest):
    pass


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class WorkoutExerciseCreate(BaseModel):
    exercise_id: int
    repetitions: int = Field(ge=1)
    sets: int = Field(ge=1)
    weight: float = Field(ge=0)


class WorkoutCreate(BaseModel):
    name: str = Field(min_length=2)
    scheduled_at: datetime
    comments: str | None = None
    exercises: list[WorkoutExerciseCreate] = Field(min_length=1)

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Upper Body Blast",
                "scheduled_at": "2026-09-01T18:00:00Z",
                "comments": "Increase bench weight this week",
                "exercises": [
                    {"exercise_id": 1, "repetitions": 10, "sets": 3, "weight": 60.0},
                    {"exercise_id": 2, "repetitions": 12, "sets": 3, "weight": 25.0},
                ],
            }
        }
    )


class WorkoutUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2)
    scheduled_at: datetime | None = None
    comments: str | None = None
    status: Literal["pending", "active", "completed"] | None = None
    exercises: list[WorkoutExerciseCreate] | None = Field(default=None, min_length=1)


class ExerciseResponse(BaseModel):
    id: int
    name: str
    description: str
    category: str
    muscle_group: str

    model_config = ConfigDict(from_attributes=True)


class WorkoutExerciseResponse(BaseModel):
    id: int
    exercise: ExerciseResponse
    repetitions: int
    sets: int
    weight: float

    model_config = ConfigDict(from_attributes=True)


class WorkoutResponse(BaseModel):
    id: int
    name: str
    scheduled_at: datetime
    status: str
    comments: str | None
    exercises: list[WorkoutExerciseResponse]


class ReportResponse(BaseModel):
    completed_workouts: int
    total_sets: int
    total_repetitions: int
    total_volume: float
