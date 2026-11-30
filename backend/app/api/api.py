from fastapi import APIRouter
from app.api.endpoints import auth, teacher, timetable, student

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(teacher.router, prefix="/teacher", tags=["Teacher Module"])
api_router.include_router(timetable.router, prefix="/timetable", tags=["Timetable & Remedial Schedule"])
api_router.include_router(student.router, prefix="/student", tags=["Student Module"])
