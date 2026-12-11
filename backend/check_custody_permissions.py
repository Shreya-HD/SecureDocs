
from database import engine
from sqlalchemy import text

query = text("""
    SELECT
        r.slug,
        p.permission_key
    FROM role_permissions rp
    JOIN roles r ON r.role_id = rp.role_id
    JOIN permissions p ON p.permission_id = rp.permission_id
    WHERE p.permission_key IN (
        'custody.view',
        'custody.create',
        'evidence.transfer'
    )
    ORDER BY r.slug, p.permission_key
""")

with engine.connect() as connection:
    rows = connection.execute(query)

    print("\nEXISTING CUSTODY PERMISSIONS\n")

    for row in rows:
        print(f"Role: {row.slug} | Permission: {row.permission_key}")

print("\nPermission check completed.")
