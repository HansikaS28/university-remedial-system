from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import settings

db_url = settings.DATABASE_URL
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)

if db_url.startswith("sqlite"):
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False},
        echo=False
    )
    # Enable foreign keys for SQLite
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
else:
    # PostgreSQL / Neon configuration
    # pool_pre_ping=True avoids disconnected SSL pipes on idle connections
    engine = create_engine(
        db_url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
        echo=False
    )


def ensure_schema_updates(target_engine=engine):
    """Idempotently add missing columns to pre-existing tables without modifying existing records."""
    inspector = inspect(target_engine)
    is_pg = target_engine.dialect.name == "postgresql"
    false_default = "FALSE" if is_pg else "0"
    true_val = "TRUE" if is_pg else "1"
    ts_type = "TIMESTAMP" if is_pg else "DATETIME"

    if inspector.has_table("users"):
        existing_cols = {col["name"] for col in inspector.get_columns("users")}
        with target_engine.begin() as conn:
            if "must_change_password" not in existing_cols:
                conn.execute(
                    text(
                        f"ALTER TABLE users ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT {false_default}"
                    )
                )
            if "is_admin" not in existing_cols:
                conn.execute(
                    text(
                        f"ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT {false_default}"
                    )
                )

            # Promote the bootstrap admin/teacher account only if no admin user exists yet
            has_admin = conn.execute(
                text(f"SELECT 1 FROM users WHERE is_admin = {true_val} OR role = 'ADMIN' LIMIT 1")
            ).fetchone()
            if not has_admin:
                bootstrap_username = settings.INITIAL_TEACHER_USERNAME or "teacher"
                conn.execute(
                    text(
                        f"UPDATE users SET is_admin = {true_val} "
                        "WHERE role = 'TEACHER' AND (LOWER(username) = LOWER(:uname) OR LOWER(username) = 'teacher' "
                        "OR id IN (SELECT user_id FROM teachers WHERE employee_id = 'EMP2024CS01'))"
                    ),
                    {"uname": bootstrap_username},
                )

    if inspector.has_table("students") and is_pg:
        student_cols = {col["name"]: col for col in inspector.get_columns("students")}
        if "user_id" in student_cols and not student_cols["user_id"].get("nullable", True):
            with target_engine.begin() as conn:
                conn.execute(text("ALTER TABLE students ALTER COLUMN user_id DROP NOT NULL"))

    if inspector.has_table("subjects"):
        subject_cols = {col["name"] for col in inspector.get_columns("subjects")}
        if "teacher_id" not in subject_cols:
            with target_engine.begin() as conn:
                conn.execute(text("ALTER TABLE subjects ADD COLUMN teacher_id INTEGER"))

    if inspector.has_table("teachers"):
        teacher_cols = {col["name"] for col in inspector.get_columns("teachers")}
        with target_engine.begin() as conn:
            if "approval_status" not in teacher_cols:
                conn.execute(
                    text(
                        "ALTER TABLE teachers ADD COLUMN approval_status VARCHAR(30) NOT NULL DEFAULT 'APPROVED'"
                    )
                )
            if "created_at" not in teacher_cols:
                conn.execute(
                    text(f"ALTER TABLE teachers ADD COLUMN created_at {ts_type}")
                )
            if "reviewed_at" not in teacher_cols:
                conn.execute(
                    text(f"ALTER TABLE teachers ADD COLUMN reviewed_at {ts_type}")
                )
            if "reviewed_by_user_id" not in teacher_cols:
                conn.execute(
                    text("ALTER TABLE teachers ADD COLUMN reviewed_by_user_id INTEGER")
                )


@event.listens_for(engine, "first_connect")
def on_first_connect(dbapi_connection, connection_record):
    """Ensure legacy local/production databases have additive columns before first ORM query."""
    cursor = dbapi_connection.cursor()
    try:
        if db_url.startswith("sqlite"):
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
            if cursor.fetchone():
                cursor.execute("PRAGMA table_info(users)")
                cols = {row[1] for row in cursor.fetchall()}
                changed = False
                if "must_change_password" not in cols:
                    cursor.execute(
                        "ALTER TABLE users ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT 0"
                    )
                    changed = True
                if "is_admin" not in cols:
                    cursor.execute(
                        "ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT 0"
                    )
                    changed = True
                cursor.execute("SELECT 1 FROM users WHERE is_admin = 1 OR role = 'ADMIN' LIMIT 1")
                if not cursor.fetchone():
                    bootstrap_username = settings.INITIAL_TEACHER_USERNAME or "teacher"
                    cursor.execute(
                        "UPDATE users SET is_admin = 1 WHERE role = 'TEACHER' AND (username = ? OR username = 'teacher')",
                        (bootstrap_username,),
                    )
                    changed = True
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='teachers'")
                if cursor.fetchone():
                    cursor.execute("PRAGMA table_info(teachers)")
                    tcols = {row[1] for row in cursor.fetchall()}
                    if "approval_status" not in tcols:
                        cursor.execute("ALTER TABLE teachers ADD COLUMN approval_status VARCHAR(30) NOT NULL DEFAULT 'APPROVED'")
                        changed = True
                    if "created_at" not in tcols:
                        cursor.execute("ALTER TABLE teachers ADD COLUMN created_at DATETIME")
                        changed = True
                    if "reviewed_at" not in tcols:
                        cursor.execute("ALTER TABLE teachers ADD COLUMN reviewed_at DATETIME")
                        changed = True
                    if "reviewed_by_user_id" not in tcols:
                        cursor.execute("ALTER TABLE teachers ADD COLUMN reviewed_by_user_id INTEGER")
                        changed = True
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='subjects'")
                if cursor.fetchone():
                    cursor.execute("PRAGMA table_info(subjects)")
                    scols = {row[1] for row in cursor.fetchall()}
                    if "teacher_id" not in scols:
                        cursor.execute("ALTER TABLE subjects ADD COLUMN teacher_id INTEGER")
                        changed = True
                if changed:
                    dbapi_connection.commit()
        else:
            cursor.execute(
                "SELECT 1 FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'users'"
            )
            if cursor.fetchone():
                cursor.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = 'users'"
                )
                ucols = {row[0] for row in cursor.fetchall()}
                changed = False
                if "must_change_password" not in ucols:
                    cursor.execute(
                        "ALTER TABLE users ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT FALSE"
                    )
                    changed = True
                if "is_admin" not in ucols:
                    cursor.execute(
                        "ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT FALSE"
                    )
                    changed = True
                cursor.execute("SELECT 1 FROM users WHERE is_admin = TRUE OR role = 'ADMIN' LIMIT 1")
                if not cursor.fetchone():
                    bootstrap_username = settings.INITIAL_TEACHER_USERNAME or "teacher"
                    cursor.execute(
                        "UPDATE users SET is_admin = TRUE WHERE role = 'TEACHER' AND (username = %s OR username = 'teacher')",
                        (bootstrap_username,),
                    )
                    changed = True
                cursor.execute(
                    "SELECT 1 FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'teachers'"
                )
                if cursor.fetchone():
                    cursor.execute(
                        "SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = 'teachers'"
                    )
                    tcols = {row[0] for row in cursor.fetchall()}
                    if "approval_status" not in tcols:
                        cursor.execute("ALTER TABLE teachers ADD COLUMN approval_status VARCHAR(30) NOT NULL DEFAULT 'APPROVED'")
                        changed = True
                    if "created_at" not in tcols:
                        cursor.execute("ALTER TABLE teachers ADD COLUMN created_at TIMESTAMP")
                        changed = True
                    if "reviewed_at" not in tcols:
                        cursor.execute("ALTER TABLE teachers ADD COLUMN reviewed_at TIMESTAMP")
                        changed = True
                    if "reviewed_by_user_id" not in tcols:
                        cursor.execute("ALTER TABLE teachers ADD COLUMN reviewed_by_user_id INTEGER")
                        changed = True
                cursor.execute(
                    "SELECT 1 FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'subjects'"
                )
                if cursor.fetchone():
                    cursor.execute(
                        "SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = 'subjects'"
                    )
                    scols = {row[0] for row in cursor.fetchall()}
                    if "teacher_id" not in scols:
                        cursor.execute("ALTER TABLE subjects ADD COLUMN teacher_id INTEGER")
                        changed = True
                if changed and not getattr(dbapi_connection, "autocommit", False):
                    dbapi_connection.commit()
    finally:
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
