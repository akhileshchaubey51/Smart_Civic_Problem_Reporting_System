"""
CampusCare Database Module (MySQL 8.0+ via mysql-connector-python)
Provides clean connection management, dictionary cursors, transaction handling,
and safe SQLite fallback when DATABASE_ENGINE=sqlite (e.g., Render deployments).
"""
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal

import mysql.connector
from mysql.connector import Error as MySQLError
from werkzeug.security import generate_password_hash

from backend.config import BASE_DIR, Config

_ENGINE = None  # 'mysql' or 'sqlite'
_INIT_LOCK = threading.RLock()
_MYSQL_SCHEMA_VERIFIED = False
_SQLITE_INITIALIZED = False
SQLITE_DB_PATH = str(BASE_DIR / 'backend' / 'campuscare.db')


def dict_row(cursor, row):
    """Convert a cursor row (dict or tuple) into a clean JSON-serializable dictionary."""
    if row is None:
        return None

    def _serialize(val):
        if isinstance(val, (datetime, date)):
            return val.isoformat()
        if isinstance(val, Decimal):
            return float(val)
        if isinstance(val, (bytes, bytearray)):
            return val.decode('utf-8', errors='replace')
        return val

    if isinstance(row, dict):
        return {k: _serialize(v) for k, v in row.items()}

    return {
        col[0]: _serialize(row[idx])
        for idx, col in enumerate(cursor.description)
    }


def _datediff(unit, start, end):
    try:
        if isinstance(start, str):
            s = datetime.fromisoformat(start.replace('Z', '+00:00'))
        elif isinstance(start, (datetime, date)):
            s = start
        else:
            s = datetime.now(timezone.utc)
        if isinstance(end, str):
            e = datetime.fromisoformat(end.replace('Z', '+00:00'))
        elif isinstance(end, (datetime, date)):
            e = end
        else:
            e = datetime.now(timezone.utc)
        return int((e - s).total_seconds() // 3600)
    except Exception:
        return 0


def get_mysql_connection(include_database=True):
    """Create and return a new MySQL connection using Config settings from .env."""
    return mysql.connector.connect(**Config.get_mysql_config(include_database=include_database))


def _ensure_mysql_compatibility():
    """
    Safely verify that optional columns and helper tables used by API routes
    exist in CampusCareDB without dropping any tables or altering seeded data.
    """
    global _MYSQL_SCHEMA_VERIFIED
    if _MYSQL_SCHEMA_VERIFIED:
        return

    with _INIT_LOCK:
        if _MYSQL_SCHEMA_VERIFIED:
            return

        conn = None
        cursor = None
        try:
            conn = get_mysql_connection(include_database=True)
            cursor = conn.cursor()

            def _get_columns(table_name):
                cursor.execute(
                    """
                    SELECT COLUMN_NAME
                    FROM INFORMATION_SCHEMA.COLUMNS
                    WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
                    """,
                    (Config.DB_NAME, table_name),
                )
                return {row[0] for row in cursor.fetchall()}

            complaint_cols = _get_columns('Complaints')
            if complaint_cols:
                alter_clauses = []
                if 'Upvotes' not in complaint_cols:
                    alter_clauses.append("ADD COLUMN Upvotes INT NOT NULL DEFAULT 0")
                if 'Latitude' not in complaint_cols:
                    alter_clauses.append("ADD COLUMN Latitude DOUBLE NULL")
                if 'Longitude' not in complaint_cols:
                    alter_clauses.append("ADD COLUMN Longitude DOUBLE NULL")
                if 'AssignedToUserID' not in complaint_cols:
                    alter_clauses.append("ADD COLUMN AssignedToUserID INT NULL")
                if 'DepartmentTag' not in complaint_cols:
                    alter_clauses.append("ADD COLUMN DepartmentTag VARCHAR(100) NULL")
                if 'AssignedAt' not in complaint_cols:
                    alter_clauses.append("ADD COLUMN AssignedAt DATETIME NULL")
                if 'AssignedNotes' not in complaint_cols:
                    alter_clauses.append("ADD COLUMN AssignedNotes VARCHAR(500) NULL")
                if alter_clauses:
                    cursor.execute(f"ALTER TABLE Complaints {', '.join(alter_clauses)}")

            notif_cols = _get_columns('Notifications')
            if notif_cols and 'UserID' not in notif_cols:
                cursor.execute("ALTER TABLE Notifications ADD COLUMN UserID INT NULL")

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS ComplaintUpvotes (
                    UpvoteID INT NOT NULL AUTO_INCREMENT,
                    ComplaintID INT NOT NULL,
                    UserID INT NOT NULL,
                    CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT PK_ComplaintUpvotes PRIMARY KEY (UpvoteID),
                    CONSTRAINT UQ_ComplaintUpvotes_Complaint_User UNIQUE (ComplaintID, UserID),
                    CONSTRAINT FK_ComplaintUpvotes_Complaints
                        FOREIGN KEY (ComplaintID) REFERENCES Complaints(ComplaintID) ON DELETE CASCADE,
                    CONSTRAINT FK_ComplaintUpvotes_Users
                        FOREIGN KEY (UserID) REFERENCES Users(UserID) ON DELETE CASCADE
                ) ENGINE = InnoDB
                """
            )

            conn.commit()
            _MYSQL_SCHEMA_VERIFIED = True
        except MySQLError:
            if conn and conn.is_connected():
                conn.rollback()
            raise
        finally:
            if cursor is not None:
                cursor.close()
            if conn is not None and conn.is_connected():
                conn.close()


def _ensure_sqlite_initialized():
    global _SQLITE_INITIALIZED
    with _INIT_LOCK:
        if _SQLITE_INITIALIZED:
            return

        conn = sqlite3.connect(SQLITE_DB_PATH, timeout=30.0)
        try:
            try:
                conn.execute("PRAGMA journal_mode = WAL")
            except Exception:
                pass
            conn.execute("PRAGMA busy_timeout = 30000")
            conn.execute("PRAGMA synchronous = NORMAL")
            cur = conn.cursor()

            cur.execute("""
            CREATE TABLE IF NOT EXISTS Users (
                UserID INTEGER PRIMARY KEY AUTOINCREMENT,
                FullName TEXT NOT NULL,
                CollegeEmail TEXT NOT NULL UNIQUE,
                PasswordHash TEXT NOT NULL,
                Role TEXT NOT NULL CHECK (Role IN ('Student', 'Admin', 'Staff')),
                Department TEXT NOT NULL,
                Course TEXT NULL,
                Phone TEXT NULL,
                ProfileImage TEXT NULL,
                CreatedAt TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now'))
            )""")

            cur.execute("""
            CREATE TABLE IF NOT EXISTS Categories (
                CategoryID INTEGER PRIMARY KEY AUTOINCREMENT,
                CategoryName TEXT NOT NULL UNIQUE,
                SLA_Hours INTEGER NOT NULL DEFAULT 48
            )""")

            cur.execute("""
            CREATE TABLE IF NOT EXISTS Complaints (
                ComplaintID INTEGER PRIMARY KEY AUTOINCREMENT,
                UserID INTEGER NOT NULL,
                CategoryID INTEGER NOT NULL,
                Title TEXT NOT NULL,
                Description TEXT NOT NULL,
                Location TEXT NOT NULL,
                Priority TEXT NOT NULL CHECK (Priority IN ('Low', 'Medium', 'High', 'Emergency')),
                Status TEXT NOT NULL DEFAULT 'Pending' CHECK (Status IN ('Pending', 'In Progress', 'Resolved', 'Rejected')),
                ImageAttachmentURL TEXT NULL,
                Upvotes INTEGER NOT NULL DEFAULT 0,
                Latitude REAL NULL,
                Longitude REAL NULL,
                AssignedToUserID INTEGER NULL,
                DepartmentTag TEXT NULL,
                AssignedAt TEXT NULL,
                AssignedNotes TEXT NULL,
                CreatedAt TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now')),
                UpdatedAt TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now')),
                FOREIGN KEY (UserID) REFERENCES Users(UserID) ON DELETE CASCADE,
                FOREIGN KEY (CategoryID) REFERENCES Categories(CategoryID),
                FOREIGN KEY (AssignedToUserID) REFERENCES Users(UserID)
            )""")

            cur.execute("""
            CREATE TABLE IF NOT EXISTS ComplaintTimeline (
                LogID INTEGER PRIMARY KEY AUTOINCREMENT,
                ComplaintID INTEGER NOT NULL,
                UpdatedByUserID INTEGER NOT NULL,
                PreviousStatus TEXT NULL,
                NewStatus TEXT NOT NULL,
                Remarks TEXT NOT NULL,
                Timestamp TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now')),
                FOREIGN KEY (ComplaintID) REFERENCES Complaints(ComplaintID) ON DELETE CASCADE,
                FOREIGN KEY (UpdatedByUserID) REFERENCES Users(UserID)
            )""")

            cur.execute("""
            CREATE TABLE IF NOT EXISTS Feedback (
                FeedbackID INTEGER PRIMARY KEY AUTOINCREMENT,
                ComplaintID INTEGER NOT NULL UNIQUE,
                UserID INTEGER NOT NULL,
                Rating INTEGER NOT NULL CHECK (Rating BETWEEN 1 AND 5),
                Comments TEXT NULL,
                CreatedAt TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now')),
                FOREIGN KEY (ComplaintID) REFERENCES Complaints(ComplaintID) ON DELETE CASCADE,
                FOREIGN KEY (UserID) REFERENCES Users(UserID)
            )""")

            cur.execute("""
            CREATE TABLE IF NOT EXISTS Notifications (
                NotificationID INTEGER PRIMARY KEY AUTOINCREMENT,
                ComplaintID INTEGER NOT NULL,
                Title TEXT NOT NULL,
                Message TEXT NOT NULL,
                Priority TEXT NOT NULL,
                CategoryName TEXT NULL,
                StudentName TEXT NULL,
                IsRead INTEGER NOT NULL DEFAULT 0,
                UserID INTEGER NULL,
                CreatedAt TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now')),
                FOREIGN KEY (ComplaintID) REFERENCES Complaints(ComplaintID) ON DELETE CASCADE,
                FOREIGN KEY (UserID) REFERENCES Users(UserID)
            )""")

            cur.execute("""
            CREATE TABLE IF NOT EXISTS ComplaintUpvotes (
                UpvoteID INTEGER PRIMARY KEY AUTOINCREMENT,
                ComplaintID INTEGER NOT NULL,
                UserID INTEGER NOT NULL,
                CreatedAt TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now')),
                UNIQUE(ComplaintID, UserID),
                FOREIGN KEY (ComplaintID) REFERENCES Complaints(ComplaintID) ON DELETE CASCADE,
                FOREIGN KEY (UserID) REFERENCES Users(UserID) ON DELETE CASCADE
            )""")

            cur.execute("SELECT COUNT(*) FROM Users")
            if cur.fetchone()[0] == 0:
                cur.execute("""
                INSERT INTO Users (FullName, CollegeEmail, PasswordHash, Role, Department, Course, Phone, ProfileImage)
                VALUES
                ('Dean of Student Affairs', 'admin@kiet.edu', ?, 'Admin', 'Campus Administration', 'Staff/Faculty', '9876543210', 'profile images/image2.jpg'),
                ('Arpit Tiwari', '2628mca0240@kiet.edu', ?, 'Student', 'Master of Computer Applications', 'MCA', '7852638748', 'profile images/image3.jpg')
                """, (
                    generate_password_hash('Admin@123'),
                    generate_password_hash('Student@123')
                ))

            cur.execute("SELECT COUNT(*) FROM Categories")
            if cur.fetchone()[0] == 0:
                categories = [
                    ('Hostel', 48),
                    ('Sanitation', 24),
                    ('Infrastructure', 72),
                    ('IT / Labs', 24),
                    ('Mess/Canteen', 12),
                    ('Electrical', 12),
                    ('Road Issues', 72),
                    ('Water Issues', 24),
                    ('Parking', 72),
                    ('Library & Academics', 24),
                    ('Security & Safety', 12),
                    ('Other Issues', 48)
                ]
                cur.executemany("INSERT INTO Categories (CategoryName, SLA_Hours) VALUES (?, ?)", categories)

            conn.commit()
            _SQLITE_INITIALIZED = True
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            conn.close()


def get_engine():
    global _ENGINE
    if _ENGINE is not None:
        return _ENGINE

    with _INIT_LOCK:
        if _ENGINE is not None:
            return _ENGINE

        target_engine = (Config.DATABASE_ENGINE or 'mysql').lower()
        if target_engine == 'sqlite':
            _ENGINE = 'sqlite'
            _ensure_sqlite_initialized()
        else:
            _ENGINE = 'mysql'
            _ensure_mysql_compatibility()
        return _ENGINE


def _adapt_sqlite_sql(query, params):
    """Adapt MySQL-style SQL queries when running in explicit SQLite fallback mode."""
    query = query.replace('%s', '?')
    query = re.sub(r'\bCURRENT_TIMESTAMP\(\)', 'SYSUTCDATETIME()', query, flags=re.IGNORECASE)
    query = re.sub(r'\bUTC_TIMESTAMP\(\)', 'SYSUTCDATETIME()', query, flags=re.IGNORECASE)
    query = re.sub(r'\bNOW\(\)', 'SYSUTCDATETIME()', query, flags=re.IGNORECASE)
    query = re.sub(r'TIMESTAMPDIFF\s*\(\s*([a-zA-Z_]\w*)\s*,', r"DATEDIFF('\1',", query, flags=re.IGNORECASE)
    query = re.sub(r'\bCAST\s*\(\s*Rating\s+AS\s+DOUBLE\s*\)', 'CAST(Rating AS REAL)', query, flags=re.IGNORECASE)
    return query, tuple(params)


@contextmanager
def get_db_connection():
    """Yield an active database connection and ensure cleanup on exit."""
    engine = get_engine()
    if engine == 'sqlite':
        conn = sqlite3.connect(SQLITE_DB_PATH, timeout=30.0)
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.create_function('DATEDIFF', 3, _datediff)
        conn.create_function('SYSUTCDATETIME', 0, lambda: datetime.now(timezone.utc).isoformat())
        try:
            yield conn
        finally:
            conn.close()
    else:
        conn = get_mysql_connection(include_database=True)
        try:
            yield conn
        finally:
            if conn.is_connected():
                conn.close()


def query_db(query, params=(), one=False):
    """Execute a read-only SQL query and return dict row(s)."""
    engine = get_engine()
    if engine == 'sqlite':
        query, params = _adapt_sqlite_sql(query, params)

    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True) if engine == 'mysql' else conn.cursor()
        try:
            cursor.execute(query, params)
            if one:
                row = cursor.fetchone()
                return dict_row(cursor, row) if row else None
            rows = cursor.fetchall()
            return [dict_row(cursor, r) for r in rows]
        finally:
            cursor.close()


def execute_db(query, params=(), commit=True):
    """
    Execute a write SQL statement (INSERT/UPDATE/DELETE) with explicit commit/rollback.
    Returns lastrowid for INSERTs, fetched rows if the statement yields rows, or rowcount.
    """
    engine = get_engine()
    if engine == 'sqlite':
        query, params = _adapt_sqlite_sql(query, params)

    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True) if engine == 'mysql' else conn.cursor()
        try:
            cursor.execute(query, params)
            if cursor.description:
                result = [dict_row(cursor, r) for r in cursor.fetchall()]
            elif cursor.lastrowid:
                result = cursor.lastrowid
            else:
                result = cursor.rowcount

            if commit:
                conn.commit()
            return result
        except Exception:
            if commit:
                conn.rollback()
            raise
        finally:
            cursor.close()


def execute_transaction(operations):
    """
    Execute a sequence of (sql, params) statements atomically in a single transaction.
    Commits if all succeed, rolls back on any error.
    """
    engine = get_engine()
    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True) if engine == 'mysql' else conn.cursor()
        results = []
        try:
            for sql, params in operations:
                if engine == 'sqlite':
                    sql, params = _adapt_sqlite_sql(sql, params)
                cursor.execute(sql, params)
                if cursor.description:
                    results.append([dict_row(cursor, r) for r in cursor.fetchall()])
                elif cursor.lastrowid:
                    results.append(cursor.lastrowid)
                else:
                    results.append(cursor.rowcount)
            conn.commit()
            return results
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
