from datetime import UTC, datetime

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import and_, select
from sqlalchemy.orm import Session, joinedload

from .auth import create_access_token, decode_token, hash_password, verify_password
from .database import Base, engine, get_db
from .models import Exercise, RevokedToken, User, Workout, WorkoutExercise
from .schemas import (
    ExerciseResponse,
    LoginRequest,
    ReportResponse,
    SignUpRequest,
    TokenResponse,
    WorkoutCreate,
    WorkoutResponse,
    WorkoutUpdate,
)
from .seed_exercises import seed

app = FastAPI(title="Workout Tracker API", version="1.0.0")
security = HTTPBearer()


@app.on_event("startup")
def startup() -> None:
    Base.metadata.create_all(bind=engine)
    seed()


def _serialize_workout(workout: Workout) -> WorkoutResponse:
    return WorkoutResponse(
        id=workout.id,
        name=workout.name,
        scheduled_at=workout.scheduled_at,
        status=workout.status,
        comments=workout.comments,
        exercises=[
            {
                "id": row.id,
                "exercise": row.exercise,
                "repetitions": row.repetitions,
                "sets": row.sets,
                "weight": row.weight,
            }
            for row in workout.workout_exercises
        ],
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)
) -> User:
    token = credentials.credentials
    try:
        payload = decode_token(token)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc

    jti = payload.get("jti")
    sub = payload.get("sub")
    if not jti or not sub:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    if db.get(RevokedToken, jti):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token revoked")

    user = db.get(User, int(sub))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/auth/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignUpRequest, db: Session = Depends(get_db)) -> TokenResponse:
    if db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(email=payload.email, password_hash=hash_password(payload.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenResponse(access_token=create_access_token(str(user.id)))


@app.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return TokenResponse(access_token=create_access_token(str(user.id)))


@app.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)
) -> None:
    try:
        payload = decode_token(credentials.credentials)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc
    jti = payload.get("jti")
    if not jti:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    if not db.get(RevokedToken, jti):
        db.add(RevokedToken(jti=jti))
        db.commit()


@app.get("/exercises", response_model=list[ExerciseResponse])
def list_exercises(
    category: str | None = None, muscle_group: str | None = None, db: Session = Depends(get_db)
) -> list[ExerciseResponse]:
    query = select(Exercise)
    if category:
        query = query.where(Exercise.category == category)
    if muscle_group:
        query = query.where(Exercise.muscle_group == muscle_group)
    return db.execute(query.order_by(Exercise.name.asc())).scalars().all()


@app.post("/workouts", response_model=WorkoutResponse, status_code=status.HTTP_201_CREATED)
def create_workout(
    payload: WorkoutCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> WorkoutResponse:
    exercise_ids = [item.exercise_id for item in payload.exercises]
    known_ids = {
        ex.id
        for ex in db.execute(select(Exercise).where(Exercise.id.in_(exercise_ids))).scalars().all()
    }
    unknown = sorted(set(exercise_ids) - known_ids)
    if unknown:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown exercise ids: {unknown}")

    workout = Workout(
        user_id=current_user.id,
        name=payload.name,
        scheduled_at=payload.scheduled_at,
        comments=payload.comments,
        status="pending",
    )
    db.add(workout)
    db.flush()

    for item in payload.exercises:
        db.add(
            WorkoutExercise(
                workout_id=workout.id,
                exercise_id=item.exercise_id,
                repetitions=item.repetitions,
                sets=item.sets,
                weight=item.weight,
            )
        )

    db.commit()
    db.refresh(workout)
    workout = db.execute(
        select(Workout)
        .options(joinedload(Workout.workout_exercises).joinedload(WorkoutExercise.exercise))
        .where(Workout.id == workout.id)
    ).unique().scalar_one()
    return _serialize_workout(workout)


@app.get("/workouts", response_model=list[WorkoutResponse])
def list_workouts(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkoutResponse]:
    query = (
        select(Workout)
        .options(joinedload(Workout.workout_exercises).joinedload(WorkoutExercise.exercise))
        .where(Workout.user_id == current_user.id)
    )
    if status_filter:
        query = query.where(Workout.status == status_filter)
    workouts = db.execute(query.order_by(Workout.scheduled_at.asc())).unique().scalars().all()
    return [_serialize_workout(workout) for workout in workouts]


@app.put("/workouts/{workout_id}", response_model=WorkoutResponse)
def update_workout(
    workout_id: int,
    payload: WorkoutUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkoutResponse:
    workout = db.execute(
        select(Workout)
        .options(joinedload(Workout.workout_exercises).joinedload(WorkoutExercise.exercise))
        .where(and_(Workout.id == workout_id, Workout.user_id == current_user.id))
    ).unique().scalar_one_or_none()
    if not workout:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workout not found")

    if payload.name is not None:
        workout.name = payload.name
    if payload.scheduled_at is not None:
        workout.scheduled_at = payload.scheduled_at
    if payload.comments is not None:
        workout.comments = payload.comments
    if payload.status is not None:
        workout.status = payload.status

    if payload.exercises is not None:
        exercise_ids = [item.exercise_id for item in payload.exercises]
        known_ids = {
            ex.id
            for ex in db.execute(select(Exercise).where(Exercise.id.in_(exercise_ids))).scalars().all()
        }
        unknown = sorted(set(exercise_ids) - known_ids)
        if unknown:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown exercise ids: {unknown}"
            )

        workout.workout_exercises.clear()
        for item in payload.exercises:
            workout.workout_exercises.append(
                WorkoutExercise(
                    exercise_id=item.exercise_id,
                    repetitions=item.repetitions,
                    sets=item.sets,
                    weight=item.weight,
                )
            )

    db.commit()
    db.refresh(workout)
    workout = db.execute(
        select(Workout)
        .options(joinedload(Workout.workout_exercises).joinedload(WorkoutExercise.exercise))
        .where(Workout.id == workout.id)
    ).unique().scalar_one()
    return _serialize_workout(workout)


@app.delete("/workouts/{workout_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workout(
    workout_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    workout = db.execute(
        select(Workout).where(and_(Workout.id == workout_id, Workout.user_id == current_user.id))
    ).scalar_one_or_none()
    if not workout:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workout not found")

    db.delete(workout)
    db.commit()


@app.get("/workouts/reports/progress", response_model=ReportResponse)
def progress_report(
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportResponse:
    now = datetime.now(UTC)
    query = (
        select(Workout)
        .options(joinedload(Workout.workout_exercises))
        .where(Workout.user_id == current_user.id)
        .where((Workout.status == "completed") | (Workout.scheduled_at < now))
    )
    if from_date:
        query = query.where(Workout.scheduled_at >= from_date)
    if to_date:
        query = query.where(Workout.scheduled_at <= to_date)

    workouts = db.execute(query).unique().scalars().all()

    total_sets = sum(item.sets for workout in workouts for item in workout.workout_exercises)
    total_repetitions = sum(
        item.repetitions * item.sets for workout in workouts for item in workout.workout_exercises
    )
    total_volume = sum(
        item.weight * item.repetitions * item.sets
        for workout in workouts
        for item in workout.workout_exercises
    )
    return ReportResponse(
        completed_workouts=len(workouts),
        total_sets=total_sets,
        total_repetitions=total_repetitions,
        total_volume=total_volume,
    )
