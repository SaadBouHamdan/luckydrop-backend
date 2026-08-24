import unittest

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.config import Settings
from app.database import Base
from app import models  # noqa: F401 - registers model metadata


class DatabaseCompatibilityTests(unittest.TestCase):
    def test_supported_database_urls(self):
        common = {"jwt_secret_key": "test-secret", "_env_file": None}
        self.assertEqual(
            Settings(database_url="sqlite:///./local.db", **common).database_url,
            "sqlite:///./local.db",
        )
        self.assertEqual(
            Settings(database_url="postgres://user:pass@host/db", **common).database_url,
            "postgresql+psycopg://user:pass@host/db",
        )
        self.assertEqual(
            Settings(database_url="postgresql://user:pass@host/db", **common).database_url,
            "postgresql+psycopg://user:pass@host/db",
        )

    def test_models_compile_to_native_postgresql_types(self):
        ddl = "\n".join(
            str(CreateTable(table).compile(dialect=postgresql.dialect()))
            for table in Base.metadata.sorted_tables
        )
        self.assertIn("TIMESTAMP WITH TIME ZONE", ddl)
        self.assertIn("NUMERIC(10, 2)", ddl)
        self.assertIn("FOREIGN KEY", ddl)
        self.assertNotIn("DATETIME", ddl)
        self.assertNotIn("AUTOINCREMENT", ddl)

    def test_critical_constraints_are_registered(self):
        constraint_names = {
            constraint.name
            for table in Base.metadata.tables.values()
            for constraint in table.constraints
            if constraint.name
        }
        self.assertTrue(
            {
                "ck_users_role",
                "ck_prizes_status",
                "ck_prizes_sold_entries_range",
                "ck_entries_positive_entry_number",
                "uq_prize_entry_number",
                "fk_entries_prize_id_prizes",
                "fk_entries_user_id_users",
                "fk_prizes_winner_user_id_users",
            }.issubset(constraint_names)
        )


if __name__ == "__main__":
    unittest.main()
