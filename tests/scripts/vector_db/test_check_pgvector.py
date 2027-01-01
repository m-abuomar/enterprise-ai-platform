from types import SimpleNamespace

import pytest

from eai.scripts.vector_db import check_pgvector


@pytest.fixture(autouse=True)
def no_env_file(tmp_path, monkeypatch):
    """The settings read .env from the current folder; run where there is none."""
    monkeypatch.chdir(tmp_path)


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self.closed = False

    def execute(self, sql):
        if self.conn.fail_on and self.conn.fail_on in sql:
            raise RuntimeError("boom")
        self.conn.statements.append(sql)

    def fetchone(self):
        return (self.conn.reported_count,)

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, count=1, fail_on=None):
        self.reported_count = count
        self.fail_on = fail_on
        self.statements = []
        self.cursor_obj = FakeCursor(self)
        self.closed = False
        self.autocommit = False

    def cursor(self):
        return self.cursor_obj

    def close(self):
        self.closed = True


@pytest.fixture
def pg(monkeypatch):
    calls = []

    def install(conn=None, error=None):
        def connect(**kwargs):
            calls.append(kwargs)
            if error:
                raise error
            return conn

        monkeypatch.setattr(check_pgvector, "psycopg2", SimpleNamespace(connect=connect))
        return calls

    return install


def test_healthy_pgvector_returns_0_runs_the_probe_and_cleans_up(pg, capsys):
    conn = FakeConnection()
    pg(conn)

    assert check_pgvector.main() == 0

    assert "functional" in capsys.readouterr().out
    assert conn.autocommit is True
    assert conn.statements[0].startswith("CREATE EXTENSION")
    assert conn.statements[-1] == "DROP TABLE healthcheck;"
    assert conn.cursor_obj.closed and conn.closed


def test_connection_settings_come_from_the_environment_with_defaults(pg, monkeypatch):
    calls = pg(FakeConnection())
    for name in ("HOST", "PORT", "USER", "DB", "PASSWORD"):
        monkeypatch.delenv(f"PGVECTOR_{name}", raising=False)
    check_pgvector.main()
    for name, value in {
        "HOST": "db",
        "PORT": "5433",
        "USER": "me",
        "DB": "mine",
        "PASSWORD": "pw",
    }.items():
        monkeypatch.setenv(f"PGVECTOR_{name}", value)
    check_pgvector.main()

    assert calls == [
        {
            "host": "pgvector",
            "port": 5432,
            "user": "capstone",
            "password": "",
            "dbname": "capstone_vectors",
        },
        {"host": "db", "port": 5433, "user": "me", "password": "pw", "dbname": "mine"},
    ]


def test_an_unreachable_database_returns_1(pg, capsys):
    pg(error=ConnectionError("refused"))

    assert check_pgvector.main() == 1

    assert "Could not reach pgvector" in capsys.readouterr().out


def test_a_failing_statement_returns_1_and_still_closes_the_connection(pg, capsys):
    conn = FakeConnection(fail_on="INSERT")
    pg(conn)

    assert check_pgvector.main() == 1

    assert "read/write check failed" in capsys.readouterr().out
    assert conn.cursor_obj.closed and conn.closed


def test_a_wrong_row_count_returns_1_after_dropping_the_probe_table(pg, capsys):
    conn = FakeConnection(count=2)
    pg(conn)

    assert check_pgvector.main() == 1

    assert conn.statements[-1] == "DROP TABLE healthcheck;"
    assert "read/write check failed" in capsys.readouterr().out


def test_a_multi_line_error_is_printed_on_one_line(pg, capsys):
    pg(error=ConnectionError("first\n  second"))

    assert check_pgvector.main() == 1

    assert "— first second\n" in capsys.readouterr().out
