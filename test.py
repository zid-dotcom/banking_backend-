from sqlalchemy import text
from app.core.database import engine

with engine.begin() as connection:
    result = connection.execute(
        text("UPDATE offices SET status = 'active' WHERE code = :code"),
        {"code": "AFX-CO-001"},
    )

    if result.rowcount != 1:
        raise RuntimeError(f"Expected to update one office; updated {result.rowcount}")

    status = connection.execute(
        text("SELECT status FROM offices WHERE code = :code"),
        {"code": "AFX-CO-001"},
    ).scalar_one()

    print(f"AFX-CO-001 status: {status}")