import asyncio
import datetime
import os
import sys
import tempfile

import pytest

backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.session import Base, ensure_phase3_schema_migrations, get_db
from app.main import app
from app.models.models import OTPVerification, User
from app.services.auth_service import _rate_limit_buckets, hash_password


@pytest.fixture()
def isolated_client_db():
    _rate_limit_buckets.clear()
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = tmp.name

    test_engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    # Create tables without PostgreSQL schemas for isolated SQLite testing
    orig_schemas = {}
    for table in Base.metadata.tables.values():
        orig_schemas[table.name] = table.schema
        table.schema = None
    Base.metadata.create_all(bind=test_engine)
    ensure_phase3_schema_migrations(test_engine)

    db = TestingSessionLocal()
    admin_user = User(
        email="admin@test.in",
        hashed_password=hash_password("AdminTestPass123!"),
        full_name="Test Admin",
        role="admin",
        is_active=True,
        is_admin=True,
    )
    manager_user = User(
        email="manager@test.in",
        hashed_password=hash_password("ManagerTestPass123!"),
        full_name="Test Scheme Manager",
        role="scheme_manager",
        is_active=True,
        is_admin=False,
    )
    db.add_all([admin_user, manager_user])
    db.commit()
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestingSessionLocal
    finally:
        app.dependency_overrides.clear()
        for table in Base.metadata.tables.values():
            table.schema = orig_schemas[table.name]
        test_engine.dispose()
        if os.path.exists(db_path):
            os.remove(db_path)


def _run(coro):
    return asyncio.run(coro)


def test_mobile_otp_register_cooldown_and_login(isolated_client_db):
    async def scenario():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"Origin": "http://localhost:5173"}) as ac:
            # 1. Send registration OTP
            r1 = await ac.post("/api/auth/otp/send", json={"phone_number": "9876543210", "purpose": "register"})
            assert r1.status_code == 200
            data1 = r1.json()
            otp = data1["dev_otp_preview"]
            assert len(otp) == 6

            # Verify OTP is NOT stored in plaintext in DB
            db = isolated_client_db()
            otp_row = db.query(OTPVerification).first()
            assert otp_row is not None
            assert otp not in otp_row.otp_hash
            db.close()

            # 2. Resend cooldown enforced (429)
            r_cool = await ac.post("/api/auth/otp/send", json={"phone_number": "9876543210", "purpose": "register"})
            assert r_cool.status_code == 429

            # 3. Register with mobile + OTP
            r_reg = await ac.post("/api/auth/register-mobile", json={
                "full_name": "Asha Citizen",
                "phone_number": "9876543210",
                "otp_code": otp,
                "password": "StrongCitizenPassword123!"
            })
            assert r_reg.status_code == 200
            reg_data = r_reg.json()
            assert reg_data["user"]["role"] == "citizen"
            assert reg_data["user"]["is_phone_verified"] is True
            assert reg_data["user"]["phone_number"] == "+919876543210"
            refresh_tok = reg_data["refresh_token"]

            # 4. Refresh token rotation works and old refresh token is revoked
            r_ref = await ac.post("/api/auth/refresh", json={"refresh_token": refresh_tok})
            assert r_ref.status_code == 200
            new_refresh = r_ref.json()["refresh_token"]
            assert new_refresh != refresh_tok

            r_ref_old = await ac.post("/api/auth/refresh", json={"refresh_token": refresh_tok})
            assert r_ref_old.status_code == 401

            # 5. Password reset via OTP revokes refresh token
            r_pw_req = await ac.post("/api/auth/password-reset/request", json={"phone_number": "9876543210"})
            assert r_pw_req.status_code == 200
            reset_otp = r_pw_req.json()["dev_otp_preview"]

            r_pw_conf = await ac.post("/api/auth/password-reset/confirm", json={
                "phone_number": "9876543210",
                "otp_code": reset_otp,
                "new_password": "UpdatedStrongPassword456!"
            })
            assert r_pw_conf.status_code == 200

            r_ref_after_reset = await ac.post("/api/auth/refresh", json={"refresh_token": new_refresh})
            assert r_ref_after_reset.status_code == 401

    _run(scenario())


def test_otp_expiry_and_login_rate_limiting(isolated_client_db):
    async def scenario():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"Origin": "http://localhost:5173"}) as ac:
            # Expired OTP check
            r1 = await ac.post("/api/auth/otp/send", json={"phone_number": "9123456789", "purpose": "register"})
            assert r1.status_code == 200
            otp = r1.json()["dev_otp_preview"]

            db = isolated_client_db()
            rec = db.query(OTPVerification).first()
            rec.expires_at = datetime.datetime.utcnow() - datetime.timedelta(minutes=1)
            db.commit()
            db.close()

            r_exp = await ac.post("/api/auth/otp/verify", json={
                "phone_number": "9123456789",
                "otp_code": otp,
                "purpose": "register"
            })
            assert r_exp.status_code == 400
            assert "expired" in r_exp.json()["detail"].lower()

            # Login rate limiting after 5 failed attempts
            for _ in range(5):
                r_fail = await ac.post("/api/auth/login", json={
                    "email": "admin@test.in",
                    "password": "WrongPassword!"
                })
                assert r_fail.status_code == 401

            r_blocked = await ac.post("/api/auth/login", json={
                "email": "admin@test.in",
                "password": "AdminTestPass123!"
            })
            assert r_blocked.status_code == 429

    _run(scenario())


def test_rbac_roles_and_admin_endpoints(isolated_client_db):
    async def scenario():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"Origin": "http://localhost:5173"}) as ac:
            # Register citizen
            r_cit = await ac.post("/api/auth/register", json={
                "email": "citizen@test.in",
                "password": "CitizenPassword123!",
                "full_name": "Citizen User"
            })
            assert r_cit.status_code == 200
            cit_token = r_cit.json()["access_token"]

            # Login scheme_manager
            r_mgr = await ac.post("/api/auth/login", json={
                "email": "manager@test.in",
                "password": "ManagerTestPass123!"
            })
            assert r_mgr.status_code == 200
            mgr_token = r_mgr.json()["access_token"]

            # Login admin
            r_adm = await ac.post("/api/auth/login", json={
                "email": "admin@test.in",
                "password": "AdminTestPass123!"
            })
            assert r_adm.status_code == 200
            adm_token = r_adm.json()["access_token"]

            # Citizen denied on /admin/schemes and /admin/users
            assert (await ac.get("/api/admin/schemes", headers={"Authorization": f"Bearer {cit_token}"})).status_code == 403
            assert (await ac.get("/api/admin/users", headers={"Authorization": f"Bearer {cit_token}"})).status_code == 403

            # Scheme Manager allowed on /admin/schemes & /admin/stats, denied on /admin/users & /admin/audit-logs
            assert (await ac.get("/api/admin/schemes", headers={"Authorization": f"Bearer {mgr_token}"})).status_code == 200
            assert (await ac.get("/api/admin/stats", headers={"Authorization": f"Bearer {mgr_token}"})).status_code == 200
            assert (await ac.get("/api/admin/users", headers={"Authorization": f"Bearer {mgr_token}"})).status_code == 403
            assert (await ac.get("/api/admin/audit-logs", headers={"Authorization": f"Bearer {mgr_token}"})).status_code == 403

            # Admin allowed on /admin/users
            r_users = await ac.get("/api/admin/users", headers={"Authorization": f"Bearer {adm_token}"})
            assert r_users.status_code == 200
            assert len(r_users.json()) == 3

    _run(scenario())
