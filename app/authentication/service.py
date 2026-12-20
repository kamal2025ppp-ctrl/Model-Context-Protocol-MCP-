"""Transactional authentication and session operations."""

import hmac
import json
import sqlite3

from app.audit.auth import record_auth
from app.authentication.bootstrap import normalize_username
from app.authentication.errors import AuthError
from app.authentication.passwords import hash_password, verify_password
from app.authentication.tokens import new_token, timestamp, token_hash
from app.database.manager import Database
from app.database.seed import ROLE_PERMISSIONS

# A fixed-format dummy hash performs the same scrypt work for unknown usernames.
DUMMY_HASH = "scrypt$v1$" + "0" * 32 + "$" + "0" * 64


class AuthService:
    def __init__(self, database: Database):
        self.database = database

    @staticmethod
    def _user_view(db: sqlite3.Connection, row: sqlite3.Row) -> dict:
        permissions = [
            item[0]
            for item in db.execute(
                """SELECT p.code FROM permissions p JOIN role_permissions rp
                ON p.id=rp.permission_id WHERE rp.role_id=? ORDER BY p.code""",
                (row["role_id"],),
            )
        ]
        return {
            "id": row["user_id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "role": row["role"],
            "permissions": [
                p for p in permissions if p in ROLE_PERMISSIONS.get(row["role"], set())
            ],
        }

    def login(
        self, username: str, password: str, *, previous_token: str | None = None
    ) -> tuple[dict, str, str, int]:
        username = normalize_username(username)
        with self.database.session() as db:
            found = db.execute(
                "SELECT id, password_hash, is_active FROM users WHERE username=?",
                (username,),
            ).fetchone()
        encoded = found["password_hash"] if found else DUMMY_HASH
        valid = verify_password(password, encoded)
        with self.database.session(write=True) as db:
            current = db.execute(
                """SELECT u.id AS user_id, u.*, r.code AS role FROM users u
                JOIN roles r ON r.id=u.role_id WHERE u.username=?""",
                (username,),
            ).fetchone()
            if (
                not valid
                or found is None
                or current is None
                or current["user_id"] != found["id"]
                or current["password_hash"] != encoded
                or not current["is_active"]
            ):
                record_auth(db, "LOGIN", "DENIED", current["user_id"] if current else None)
            else:
                setting = db.execute(
                    "SELECT value_json FROM system_settings WHERE key='admin_session_ttl_seconds'"
                ).fetchone()
                ttl = json.loads(setting[0]) if setting else None
                if type(ttl) is not int or not 1 <= ttl <= 1800:
                    raise AuthError(503, "SESSION_CONFIGURATION_INVALID")
                # Replace only the previous session in this browser context.
                # Other tabs and devices retain their independently issued sessions.
                previous = db.execute(
                    "SELECT id, user_id FROM admin_sessions WHERE token_hash=? AND revoked_at IS NULL",
                    (token_hash(previous_token),),
                ).fetchone()
                if previous is not None:
                    db.execute(
                        "UPDATE admin_sessions SET revoked_at=? WHERE id=?",
                        (timestamp(), previous["id"]),
                    )
                    record_auth(db, "LOGOUT", "SUCCESS", previous["user_id"], previous["id"])
                session, csrf = new_token(), new_token()
                sid = db.execute(
                    """INSERT INTO admin_sessions (user_id, token_hash, csrf_hash, expires_at)
                    VALUES (?, ?, ?, ?)""",
                    (current["user_id"], token_hash(session), token_hash(csrf), timestamp(ttl)),
                ).lastrowid
                record_auth(db, "LOGIN", "SUCCESS", current["user_id"], sid)
                return self._user_view(db, current), session, csrf, ttl
        raise AuthError(401, "INVALID_CREDENTIALS")

    @staticmethod
    def require_session(db: sqlite3.Connection, token: str | None) -> sqlite3.Row:
        digest = token_hash(token)
        row = db.execute(
            """SELECT s.id AS session_id, s.csrf_hash, s.expires_at, u.id AS user_id,
            u.username, u.display_name, u.role_id, u.password_hash, r.code AS role
            FROM admin_sessions s JOIN users u ON u.id=s.user_id
            JOIN roles r ON r.id=u.role_id
            WHERE s.token_hash=? AND s.revoked_at IS NULL AND s.expires_at>? AND u.is_active=1""",
            (digest, timestamp()),
        ).fetchone()
        if row is None:
            raise AuthError(401, "SESSION_INVALID")
        return row

    @staticmethod
    def require_csrf(row: sqlite3.Row, csrf: str | None, header: str | None) -> None:
        digest = token_hash(csrf)
        header_digest = token_hash(header)
        if (
            digest is None
            or header_digest is None
            or not hmac.compare_digest(digest, header_digest)
            or not hmac.compare_digest(digest, row["csrf_hash"])
        ):
            raise AuthError(403, "CSRF_INVALID")

    def me(self, token: str | None) -> dict:
        with self.database.session() as db:
            return self._user_view(db, self.require_session(db, token))

    def logout(self, token: str | None, csrf: str | None, header: str | None) -> None:
        with self.database.session(write=True) as db:
            row = self.require_session(db, token)
            self.require_csrf(row, csrf, header)
            db.execute(
                "UPDATE admin_sessions SET revoked_at=? WHERE id=?",
                (timestamp(), row["session_id"]),
            )
            record_auth(db, "LOGOUT", "SUCCESS", row["user_id"], row["session_id"])

    def change_password(
        self,
        token: str | None,
        csrf: str | None,
        header: str | None,
        current_password: str,
        new_password: str,
    ) -> None:
        with self.database.session() as db:
            row = self.require_session(db, token)
            self.require_csrf(row, csrf, header)
            encoded = row["password_hash"]
        valid = verify_password(current_password, encoded)
        replacement = hash_password(new_password) if valid else None
        with self.database.session(write=True) as db:
            row = self.require_session(db, token)
            self.require_csrf(row, csrf, header)
            if not valid or row["password_hash"] != encoded:
                record_auth(db, "PASSWORD_CHANGE", "DENIED", row["user_id"], row["session_id"])
            else:
                db.execute(
                    "UPDATE users SET password_hash=? WHERE id=?",
                    (replacement, row["user_id"]),
                )
                db.execute(
                    "UPDATE admin_sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
                    (timestamp(), row["user_id"]),
                )
                record_auth(db, "PASSWORD_CHANGE", "SUCCESS", row["user_id"], row["session_id"])
                return
        raise AuthError(401, "INVALID_CREDENTIALS")

    def sessions(self, token: str | None, offset: int, limit: int) -> dict:
        with self.database.session() as db:
            row = self.require_session(db, token)
            user_id = row["user_id"]
            total = db.execute(
                "SELECT count(*) FROM admin_sessions WHERE user_id=?", (user_id,)
            ).fetchone()[0]
            result = [
                dict(item)
                for item in db.execute(
                    """SELECT id, expires_at, revoked_at FROM admin_sessions
                    WHERE user_id=? ORDER BY id DESC LIMIT ? OFFSET ?""",
                    (user_id, limit, offset),
                )
            ]
            now = timestamp()
            for item in result:
                item["active"] = item["revoked_at"] is None and item["expires_at"] > now
                item["current"] = item["id"] == row["session_id"]
            return {"items": result, "total": total, "offset": offset, "limit": limit}

    def revoke(
        self,
        token: str | None,
        csrf: str | None,
        header: str | None,
        session_id: int,
    ) -> bool:
        with self.database.session(write=True) as db:
            row = self.require_session(db, token)
            self.require_csrf(row, csrf, header)
            target = db.execute(
                "SELECT user_id, revoked_at FROM admin_sessions WHERE id=?",
                (session_id,),
            ).fetchone()
            permissions = self._user_view(db, row)["permissions"]
            if target is None or (
                target["user_id"] != row["user_id"] and "sessions.revoke" not in permissions
            ):
                raise AuthError(404, "SESSION_NOT_FOUND")
            db.execute(
                "UPDATE admin_sessions SET revoked_at=? WHERE id=? AND revoked_at IS NULL",
                (timestamp(), session_id),
            )
            record_auth(db, "SESSION_REVOKE", "SUCCESS", row["user_id"], session_id)
            return session_id == row["session_id"]
