from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.schema import CreateSchema
from app.config import settings

# Handle SQLite specific parameters
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=(not settings.DATABASE_URL.startswith("sqlite")),
    echo=False
)

# Keep the application split into two logical PostgreSQL schemas. SQLite has
# no equivalent schema support, so local/demo SQLite databases keep using the
# default schema.
SCHEMES_SCHEMA = "schemes" if engine.dialect.name == "postgresql" else None
CREDENTIALS_SCHEMA = "credentials" if engine.dialect.name == "postgresql" else None


def _lockdown_credentials_schema(connection) -> None:
    """Keep the credentials schema private and inaccessible to Supabase Data API roles."""
    connection.execute(text("REVOKE ALL ON SCHEMA credentials FROM PUBLIC"))
    connection.execute(text("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                REVOKE ALL ON SCHEMA credentials FROM anon;
                REVOKE ALL ON ALL TABLES IN SCHEMA credentials FROM anon;
                REVOKE ALL ON ALL SEQUENCES IN SCHEMA credentials FROM anon;
                ALTER DEFAULT PRIVILEGES IN SCHEMA credentials REVOKE ALL ON TABLES FROM anon;
                ALTER DEFAULT PRIVILEGES IN SCHEMA credentials REVOKE ALL ON SEQUENCES FROM anon;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                REVOKE ALL ON SCHEMA credentials FROM authenticated;
                REVOKE ALL ON ALL TABLES IN SCHEMA credentials FROM authenticated;
                REVOKE ALL ON ALL SEQUENCES IN SCHEMA credentials FROM authenticated;
                ALTER DEFAULT PRIVILEGES IN SCHEMA credentials REVOKE ALL ON TABLES FROM authenticated;
                ALTER DEFAULT PRIVILEGES IN SCHEMA credentials REVOKE ALL ON SEQUENCES FROM authenticated;
            END IF;
        END $$;
    """))


def ensure_schemas(connection=None):
    """Create the app's PostgreSQL schemas when explicitly initializing DB tables."""
    if engine.dialect.name != "postgresql":
        return
    if connection is not None:
        connection.execute(CreateSchema("schemes", if_not_exists=True))
        connection.execute(CreateSchema("credentials", if_not_exists=True))
        _lockdown_credentials_schema(connection)
        return
    with engine.begin() as conn:
        conn.execute(CreateSchema("schemes", if_not_exists=True))
        conn.execute(CreateSchema("credentials", if_not_exists=True))
        _lockdown_credentials_schema(conn)


def ensure_phase3_schema_migrations(target_engine=engine) -> None:
    """Idempotently add Phase 3 RBAC & mobile OTP columns to existing users table."""
    if target_engine.dialect.name == "postgresql":
        with target_engine.begin() as conn:
            conn.execute(text("ALTER TABLE credentials.users ADD COLUMN IF NOT EXISTS role VARCHAR(32) NOT NULL DEFAULT 'citizen'"))
            conn.execute(text("ALTER TABLE credentials.users ADD COLUMN IF NOT EXISTS phone_number VARCHAR(20)"))
            conn.execute(text("ALTER TABLE credentials.users ADD COLUMN IF NOT EXISTS is_phone_verified BOOLEAN NOT NULL DEFAULT FALSE"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_credentials_users_phone_number ON credentials.users (phone_number)"))
            conn.execute(text("UPDATE credentials.users SET role = 'admin' WHERE is_admin = TRUE AND role = 'citizen'"))
            _lockdown_credentials_schema(conn)
    else:
        with target_engine.begin() as conn:
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()}
            if not cols:
                return
            if "role" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(32) NOT NULL DEFAULT 'citizen'"))
            if "phone_number" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN phone_number VARCHAR(20)"))
            if "is_phone_verified" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN is_phone_verified BOOLEAN NOT NULL DEFAULT 0"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_phone_number ON users (phone_number)"))
            conn.execute(text("UPDATE users SET role = 'admin' WHERE is_admin = 1 AND role = 'citizen'"))


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
