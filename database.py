"""Uses Supabase (Postgres) when DATABASE_URL is set, otherwise a local SQLite file."""
import os, sqlite3, threading

class Postgres:
    def __init__(self, url):
        self.url, self.lock = url, threading.Lock()
        self.open()

    def open(self):
        import psycopg
        self.conn = psycopg.connect(self.url, autocommit=True, prepare_threshold=None, connect_timeout=10)

    def execute(self, sql, params=()):
        import psycopg
        sql = (sql.replace("?", "%s").replace("integer primary key", "serial primary key")
                  .replace("add column ", "add column if not exists ")
                  .replace("create view if not exists", "create or replace view"))
        with self.lock:
            try:
                return self.conn.execute(sql, params or None)
            except psycopg.OperationalError:
                self.open()          # the connection dropped while the app was idle
                return self.conn.execute(sql, params or None)

    def secure(self):
        """Stop Supabase's public web API from reading the tables; the app's own login still can."""
        self.execute("alter table runs enable row level security")
        self.execute("alter table reviews enable row level security")
        self.execute("alter view active set (security_invoker = true)")

    def commit(self):
        pass

class SQLite:
    def __init__(self):
        self.conn = sqlite3.connect("runs.db", check_same_thread=False)

    def execute(self, sql, params=()):
        return self.conn.execute(sql, params)

    def secure(self):
        pass

    def commit(self):
        self.conn.commit()

def connect():
    url = os.getenv("DATABASE_URL")
    return Postgres(url) if url else SQLite()
