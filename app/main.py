import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import auth, users, employees, offices, dashboard, roles

tags_metadata = [
    {"name": "Public APIs", "description": "No login needed."},
    {"name": "All Logged-in Users", "description": "Any valid login."},
    {"name": "Super Admin APIs", "description": "URL /superadmin/... Only SUPER_ADMIN."},
    {"name": "IT Admin APIs", "description": "URL /itadmin/... IT_ADMIN and SUPER_ADMIN."},
    {"name": "HR Head APIs", "description": "URL /hr/... HR_HEAD and SUPER_ADMIN."},
    {"name": "Central Dashboard APIs", "description": "CEO, GM, and SUPER_ADMIN read-only dashboard."},
]

app = FastAPI(title="AFX Society ERP", openapi_tags=tags_metadata)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://localhost:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(employees.router)
app.include_router(offices.router)
app.include_router(dashboard.router)
app.include_router(roles.router)


@app.get("/", include_in_schema=False)
def health():
    return {"status": "ok"}