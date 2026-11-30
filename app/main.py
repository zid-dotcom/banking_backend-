from fastapi import FastAPI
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

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(employees.router)
app.include_router(offices.router)
app.include_router(dashboard.router)
app.include_router(roles.router)


@app.get("/", include_in_schema=False)
def health():
    return {"status": "ok"}