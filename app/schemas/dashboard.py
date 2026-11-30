from pydantic import BaseModel


class CentralDashboardOut(BaseModel):
    central_offices: int
    states: int
    districts: int
    branches: int
    shops: int
    warehouses: int
    collection_centres: int
    active_offices: int
    inactive_offices: int
    total_employees: int
    active_employees: int
    inactive_employees: int
    total_users: int
    active_users: int
    inactive_users: int
