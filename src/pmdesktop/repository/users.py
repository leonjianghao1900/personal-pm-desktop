"""User persistence. Public queries never return password_hash."""

from __future__ import annotations

from pmdesktop.repository.connection import Database
from pmdesktop.util import utcnow

USER_PUBLIC = """
SELECT u.id, u.email, u.display_name, u.role, u.workspace_id,
       u.must_rotate_password, u.created_at, u.updated_at, w.name AS workspace_name
FROM users u
LEFT JOIN workspaces w ON w.id = u.workspace_id
"""


class UserRepository:
    def __init__(self, db: Database):
        self.db = db

    def count(self) -> int:
        row = self.db.fetch_one("SELECT COUNT(*) AS n FROM users")
        return int(row["n"]) if row else 0

    def count_admins(self) -> int:
        row = self.db.fetch_one("SELECT COUNT(*) AS n FROM users WHERE role = 'admin'")
        return int(row["n"]) if row else 0

    def list_all(self) -> list[dict]:
        return self.db.fetch_all(USER_PUBLIC + " ORDER BY u.id")

    def get(self, user_id: int) -> dict | None:
        return self.db.fetch_one(USER_PUBLIC + " WHERE u.id = ?", (user_id,))

    def get_auth_row(self, email: str) -> dict | None:
        return self.db.fetch_one(
            """
            SELECT u.id, u.email, u.password_hash, u.display_name, u.role, u.workspace_id,
                   u.must_rotate_password, u.created_at, w.name AS workspace_name
            FROM users u
            LEFT JOIN workspaces w ON w.id = u.workspace_id
            WHERE u.email = ?
            """,
            (email,),
        )

    def insert(
        self,
        *,
        email: str,
        password_hash: str,
        display_name: str,
        role: str,
        workspace_id: int | None,
        must_rotate_password: int = 0,
        commit: bool = True,
    ) -> dict:
        now = utcnow()
        self.db.execute(
            """
            INSERT INTO users (
              email, password_hash, display_name, role, workspace_id,
              must_rotate_password, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                email,
                password_hash,
                display_name,
                role,
                workspace_id,
                must_rotate_password,
                now,
                now,
            ),
        )
        if commit:
            self.db.commit()
        created = self.get_auth_row(email)
        assert created is not None
        public = self.get(int(created["id"]))
        assert public is not None
        return public

    def update(self, user_id: int, values: dict) -> dict | None:
        if not values:
            return self.get(user_id)
        values = dict(values)
        values["updated_at"] = utcnow()
        assignments = ", ".join(f"{column} = ?" for column in values)
        self.db.execute(
            f"UPDATE users SET {assignments} WHERE id = ?",
            tuple(values.values()) + (user_id,),
        )
        self.db.commit()
        return self.get(user_id)

    def delete(self, user_id: int) -> bool:
        cursor = self.db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        self.db.commit()
        return cursor.rowcount > 0
