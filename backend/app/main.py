from fastapi import FastAPI

from app.routers import exercise

app = FastAPI(title="Apex API")
app.include_router(exercise.router)
