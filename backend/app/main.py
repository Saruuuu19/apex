from fastapi import FastAPI

from app.routers import auth, exercise, routine

app = FastAPI(title="Apex API")
app.include_router(auth.router)
app.include_router(exercise.router)
app.include_router(routine.router)
