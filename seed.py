from getpass import getpass
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.employee import Employee  # noqa: F401
from app.models.office import Office
from app.models.role import Role
from app.models.user import User

db = SessionLocal()

# 1. Offices: Central + 3 states
central = db.query(Office).filter_by(code="AFX-CO-001").first()
if not central:
    central = Office(code="AFX-CO-001", name="Central Office India", office_type="central")
    db.add(central)
    db.flush()

for code, name in [("AFX-ST-KL", "Kerala"), ("AFX-ST-TN", "Tamil Nadu"), ("AFX-ST-KA", "Karnataka")]:
    state = db.query(Office).filter_by(code=code).first()
    if not state:
        state = Office(code=code, name=name, office_type="state", parent_id=central.id)
        db.add(state)
        db.flush()
        state.state_id = state.id

# 2. Roles
ROLES = [
    ("SUPER_ADMIN", "Super Admin"),
    ("CEO", "CEO"), ("GM", "General Manager"), ("FINANCE_HEAD", "Finance Head"),
    ("HR_HEAD", "HR Head"), ("IT_ADMIN", "IT Administrator"), ("INTERNAL_AUDITOR", "Internal Auditor"),
    ("STATE_MANAGER", "State Manager"), ("STATE_ACCOUNTANT", "State Accountant"),
    ("STATE_COORDINATOR", "State Coordinator"),
    ("DISTRICT_MANAGER", "District Manager"), ("FIELD_OFFICER", "Field Officer"),
    ("DISTRICT_ACCOUNTANT", "District Accountant"),
    ("BRANCH_MANAGER", "Branch Manager"), ("CASHIER", "Cashier"),
    ("BRANCH_ACCOUNTANT", "Branch Accountant"), ("MEMBER_SERVICE", "Member Service Executive"),
    ("SHOP_MANAGER", "Shop Manager"), ("SALES_STAFF", "Sales Staff"), ("BILLING_OPERATOR", "Billing Operator"),
    ("WAREHOUSE_MANAGER", "Warehouse Manager"), ("STOCK_ASSISTANT", "Stock Assistant"),
    ("QUALITY_INSPECTOR", "Quality Inspector"),
    ("AGRICULTURE_OFFICER", "Agriculture Officer"), ("FIELD_ASSISTANT", "Field Assistant"),
]
for code, name in ROLES:
    if not db.query(Role).filter_by(code=code).first():
        db.add(Role(code=code, name=name))
db.flush()

# 3. First IT Administrator
if not db.query(User).filter_by(username="itadmin").first():
    password = getpass("Set password for first IT Admin (username: itadmin): ")
    it_role = db.query(Role).filter_by(code="IT_ADMIN").first()
    db.add(User(
        username="itadmin",
        password_hash=hash_password(password),
        full_name="IT Administrator",
        role_id=it_role.id,
        office_id=central.id,
    ))

# 4. Super Admin
if not db.query(User).filter_by(username="superadmin").first():
    password = getpass("Set password for SUPER ADMIN (username: superadmin): ")
    sa_role = db.query(Role).filter_by(code="SUPER_ADMIN").first()
    db.add(User(
        username="superadmin",
        password_hash=hash_password(password),
        full_name="Super Admin",
        role_id=sa_role.id,
        office_id=central.id,
    ))

db.commit()
db.close()
print("Seed complete.")