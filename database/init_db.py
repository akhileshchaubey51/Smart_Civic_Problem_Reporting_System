"""
CampusCare Database Initializer (MySQL 8.0+)
Safely ensures CampusCareDB tables exist without dropping existing tables
or overwriting already-seeded categories, users, complaints, timelines, or feedback.
"""
import os
import sys
import mysql.connector
from mysql.connector import Error
from werkzeug.security import generate_password_hash
from dotenv import load_dotenv

# Load environment variables from project root .env
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

DB_HOST = os.getenv('DB_HOST', '127.0.0.1')
DB_PORT = int(os.getenv('DB_PORT', '3306'))
DB_NAME = os.getenv('DB_NAME', 'CampusCareDB')
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')

SEED_CATEGORIES = [
    (1, 'Hostel', 48),
    (2, 'Sanitation', 24),
    (3, 'Infrastructure', 72),
    (4, 'IT / Labs', 24),
    (5, 'Mess/Canteen', 12),
    (6, 'Electrical', 12),
    (7, 'Road Issues', 72),
    (8, 'Water Issues', 24),
    (9, 'Parking', 72),
    (10, 'Library & Academics', 24),
    (11, 'Security & Safety', 12),
    (12, 'Other Issues', 48),
]


def get_connection(database=None):
    config = {
        'host': DB_HOST,
        'port': DB_PORT,
        'user': DB_USER,
        'password': DB_PASSWORD,
        'charset': 'utf8mb4',
        'collation': 'utf8mb4_unicode_ci',
        'autocommit': False,
    }
    if database:
        config['database'] = database
    return mysql.connector.connect(**config)


def ensure_tables(cursor):
    """Create missing tables safely without dropping existing data."""
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS Users (
        UserID INT NOT NULL AUTO_INCREMENT,
        FullName VARCHAR(100) NOT NULL,
        CollegeEmail VARCHAR(150) NOT NULL,
        PasswordHash VARCHAR(255) NOT NULL,
        Role VARCHAR(20) NOT NULL,
        Department VARCHAR(100) NOT NULL,
        Course VARCHAR(50) NULL,
        Phone VARCHAR(20) NULL,
        ProfileImage VARCHAR(500) NULL,
        CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT PK_Users PRIMARY KEY (UserID),
        CONSTRAINT UQ_Users_CollegeEmail UNIQUE (CollegeEmail),
        CONSTRAINT CK_Users_Role CHECK (Role IN ('Student', 'Admin'))
    ) ENGINE = InnoDB
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS Categories (
        CategoryID INT NOT NULL AUTO_INCREMENT,
        CategoryName VARCHAR(50) NOT NULL,
        SLA_Hours INT NOT NULL DEFAULT 48,
        CONSTRAINT PK_Categories PRIMARY KEY (CategoryID),
        CONSTRAINT UQ_Categories_Name UNIQUE (CategoryName),
        CONSTRAINT CK_Categories_SLA CHECK (SLA_Hours > 0)
    ) ENGINE = InnoDB
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS Complaints (
        ComplaintID INT NOT NULL AUTO_INCREMENT,
        UserID INT NOT NULL,
        CategoryID INT NOT NULL,
        Title VARCHAR(200) NOT NULL,
        Description TEXT NOT NULL,
        Location VARCHAR(100) NOT NULL,
        Priority VARCHAR(20) NOT NULL,
        Status VARCHAR(20) NOT NULL DEFAULT 'Pending',
        ImageAttachmentURL VARCHAR(500) NULL,
        Upvotes INT NOT NULL DEFAULT 0,
        Latitude DOUBLE NULL,
        Longitude DOUBLE NULL,
        AssignedToUserID INT NULL,
        DepartmentTag VARCHAR(100) NULL,
        AssignedAt DATETIME NULL,
        AssignedNotes VARCHAR(500) NULL,
        CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        CONSTRAINT PK_Complaints PRIMARY KEY (ComplaintID),
        CONSTRAINT CK_Complaints_Priority CHECK (Priority IN ('Low', 'Medium', 'High', 'Emergency')),
        CONSTRAINT CK_Complaints_Status CHECK (Status IN ('Pending', 'In Progress', 'Resolved', 'Rejected')),
        CONSTRAINT FK_Complaints_Users FOREIGN KEY (UserID) REFERENCES Users(UserID) ON DELETE CASCADE,
        CONSTRAINT FK_Complaints_Categories FOREIGN KEY (CategoryID) REFERENCES Categories(CategoryID) ON DELETE RESTRICT
    ) ENGINE = InnoDB
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS ComplaintTimeline (
        LogID INT NOT NULL AUTO_INCREMENT,
        ComplaintID INT NOT NULL,
        UpdatedByUserID INT NOT NULL,
        PreviousStatus VARCHAR(20) NULL,
        NewStatus VARCHAR(20) NOT NULL,
        Remarks VARCHAR(500) NOT NULL,
        `Timestamp` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT PK_ComplaintTimeline PRIMARY KEY (LogID),
        CONSTRAINT CK_Timeline_PreviousStatus CHECK (
            PreviousStatus IS NULL OR
            PreviousStatus IN ('Pending', 'In Progress', 'Resolved', 'Rejected')
        ),
        CONSTRAINT CK_Timeline_NewStatus CHECK (NewStatus IN ('Pending', 'In Progress', 'Resolved', 'Rejected')),
        CONSTRAINT FK_ComplaintTimeline_Complaints FOREIGN KEY (ComplaintID) REFERENCES Complaints(ComplaintID) ON DELETE CASCADE,
        CONSTRAINT FK_ComplaintTimeline_Users FOREIGN KEY (UpdatedByUserID) REFERENCES Users(UserID) ON DELETE RESTRICT
    ) ENGINE = InnoDB
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS Feedback (
        FeedbackID INT NOT NULL AUTO_INCREMENT,
        ComplaintID INT NOT NULL,
        UserID INT NOT NULL,
        Rating INT NOT NULL,
        Comments VARCHAR(1000) NULL,
        CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT PK_Feedback PRIMARY KEY (FeedbackID),
        CONSTRAINT UQ_Feedback_ComplaintID UNIQUE (ComplaintID),
        CONSTRAINT CK_Feedback_Rating CHECK (Rating BETWEEN 1 AND 5),
        CONSTRAINT FK_Feedback_Complaints FOREIGN KEY (ComplaintID) REFERENCES Complaints(ComplaintID) ON DELETE CASCADE,
        CONSTRAINT FK_Feedback_Users FOREIGN KEY (UserID) REFERENCES Users(UserID) ON DELETE RESTRICT
    ) ENGINE = InnoDB
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS Notifications (
        NotificationID INT NOT NULL AUTO_INCREMENT,
        ComplaintID INT NOT NULL,
        Title VARCHAR(200) NOT NULL,
        Message VARCHAR(500) NOT NULL,
        Priority VARCHAR(20) NOT NULL,
        CategoryName VARCHAR(50) NULL,
        StudentName VARCHAR(100) NULL,
        IsRead BOOLEAN NOT NULL DEFAULT FALSE,
        UserID INT NULL,
        CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT PK_Notifications PRIMARY KEY (NotificationID),
        CONSTRAINT CK_Notifications_Priority CHECK (Priority IN ('Low', 'Medium', 'High', 'Emergency')),
        CONSTRAINT FK_Notifications_Complaints FOREIGN KEY (ComplaintID) REFERENCES Complaints(ComplaintID) ON DELETE CASCADE
    ) ENGINE = InnoDB
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS ComplaintUpvotes (
        UpvoteID INT NOT NULL AUTO_INCREMENT,
        ComplaintID INT NOT NULL,
        UserID INT NOT NULL,
        CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT PK_ComplaintUpvotes PRIMARY KEY (UpvoteID),
        CONSTRAINT UQ_ComplaintUpvotes_Complaint_User UNIQUE (ComplaintID, UserID),
        CONSTRAINT FK_ComplaintUpvotes_Complaints FOREIGN KEY (ComplaintID) REFERENCES Complaints(ComplaintID) ON DELETE CASCADE,
        CONSTRAINT FK_ComplaintUpvotes_Users FOREIGN KEY (UserID) REFERENCES Users(UserID) ON DELETE CASCADE
    ) ENGINE = InnoDB
    """)

    # Add missing optional columns on existing tables safely
    cursor.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'Complaints'
        """,
        (DB_NAME,),
    )
    complaint_cols = {row[0] for row in cursor.fetchall()}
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

    cursor.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'Notifications'
        """,
        (DB_NAME,),
    )
    notif_cols = {row[0] for row in cursor.fetchall()}
    if 'UserID' not in notif_cols:
        cursor.execute("ALTER TABLE Notifications ADD COLUMN UserID INT NULL")


def init_database():
    print(f"[*] Connecting to MySQL Server at {DB_HOST}:{DB_PORT}...")

    server_conn = None
    try:
        server_conn = get_connection(database=None)
        cursor = server_conn.cursor()
        cursor.execute(
            f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        server_conn.commit()
        cursor.close()
        server_conn.close()
        print(f"[+] Database '{DB_NAME}' is ready.")
    except Error as e:
        if server_conn and server_conn.is_connected():
            server_conn.close()
        print(f"[-] Error connecting to MySQL Server: {e}")
        sys.exit(1)

    conn = None
    cursor = None
    try:
        conn = get_connection(database=DB_NAME)
        cursor = conn.cursor()
        print(f"[*] Connected to `{DB_NAME}`.")

        ensure_tables(cursor)

        # Seed categories only if missing
        cursor.execute("SELECT COUNT(*) FROM Categories")
        if cursor.fetchone()[0] == 0:
            cursor.executemany(
                "INSERT INTO Categories (CategoryID, CategoryName, SLA_Hours) VALUES (%s, %s, %s)",
                SEED_CATEGORIES,
            )
            print("[+] Seeded 12 default categories.")

        # Seed initial admin and student accounts if not already present
        admin_email = "admin@kiet.edu"
        cursor.execute("SELECT UserID FROM Users WHERE CollegeEmail = %s", (admin_email,))
        adm_row = cursor.fetchone()
        if not adm_row:
            admin_pwd_hash = generate_password_hash("Admin@123")
            cursor.execute(
                """
                INSERT INTO Users (FullName, CollegeEmail, PasswordHash, Role, Department, Course, Phone)
                VALUES (%s, %s, %s, 'Admin', 'Campus Administration', 'Staff/Faculty', %s)
                """,
                ("Dean of Student Affairs", admin_email, admin_pwd_hash, "9876543210"),
            )
            adm_id = cursor.lastrowid
            print(f"[+] Seeded Admin: {admin_email} (Password: Admin@123)")
        else:
            adm_id = adm_row[0]

        student_email = "2628mca0240@kiet.edu"
        cursor.execute("SELECT UserID FROM Users WHERE CollegeEmail = %s", (student_email,))
        std_row = cursor.fetchone()
        if not std_row:
            student_pwd_hash = generate_password_hash("Student@123")
            cursor.execute(
                """
                INSERT INTO Users (FullName, CollegeEmail, PasswordHash, Role, Department, Course, Phone)
                VALUES (%s, %s, %s, 'Student', 'Master of Computer Applications', 'MCA', %s)
                """,
                ("Arpit Tiwari", student_email, student_pwd_hash, "7852638748"),
            )
            std1_id = cursor.lastrowid
            print(f"[+] Seeded Student: {student_email} (Password: Student@123)")
        else:
            std1_id = std_row[0]

        if not adm_id:
            adm_id = std1_id

        # Fetch Category IDs
        cursor.execute("SELECT CategoryID, CategoryName FROM Categories")
        cat_map = {row[1]: row[0] for row in cursor.fetchall()}

        # Seed sample complaints only if Complaints table is empty
        cursor.execute("SELECT COUNT(*) FROM Complaints")
        complaint_count = cursor.fetchone()[0]

        if complaint_count == 0:
            print("[*] Seeding sample grievance cases...")

            # Complaint 1: In Progress IT issue
            cursor.execute(
                """
                INSERT INTO Complaints
                    (UserID, CategoryID, Title, Description, Location, Priority, Status, ImageAttachmentURL)
                VALUES
                    (%s, %s, %s, %s, %s, 'High', 'In Progress', NULL)
                """,
                (
                    std1_id,
                    cat_map.get('IT / Labs', 4),
                    "Core Switch Down in Lab 302",
                    "Ethernet ports on rows 3 and 4 are not providing network access. Affecting the ongoing distributed systems practicals.",
                    "Academic Block B, Lab 302",
                ),
            )
            c1_id = cursor.lastrowid

            cursor.executemany(
                """
                INSERT INTO ComplaintTimeline
                    (ComplaintID, UpdatedByUserID, PreviousStatus, NewStatus, Remarks)
                VALUES (%s, %s, %s, %s, %s)
                """,
                [
                    (c1_id, std1_id, None, 'Pending', 'Complaint submitted via Student Web Portal.'),
                    (c1_id, adm_id, 'Pending', 'In Progress', 'Network engineering team dispatched with replacement switch.'),
                ],
            )

            # Complaint 2: Resolved Electrical issue
            cursor.execute(
                """
                INSERT INTO Complaints
                    (UserID, CategoryID, Title, Description, Location, Priority, Status, ImageAttachmentURL)
                VALUES
                    (%s, %s, %s, %s, %s, 'Emergency', 'Resolved', NULL)
                """,
                (
                    std1_id,
                    cat_map.get('Electrical', 6),
                    "Sparking MCB in Corridor Junction Box",
                    "Frequent sparking and burning smell from the main electrical junction panel near the emergency exit.",
                    "Hostel Block 4, 2nd Floor Corridor",
                ),
            )
            c2_id = cursor.lastrowid

            cursor.executemany(
                """
                INSERT INTO ComplaintTimeline
                    (ComplaintID, UpdatedByUserID, PreviousStatus, NewStatus, Remarks)
                VALUES (%s, %s, %s, %s, %s)
                """,
                [
                    (c2_id, std1_id, None, 'Pending', 'Emergency alert logged.'),
                    (c2_id, adm_id, 'Pending', 'In Progress', 'Main power isolated, electrician assigned immediately.'),
                    (c2_id, adm_id, 'In Progress', 'Resolved', 'Faulty MCB replaced and thermal scan verified safe.'),
                ],
            )

            cursor.execute(
                """
                INSERT INTO Feedback (ComplaintID, UserID, Rating, Comments)
                VALUES (%s, %s, %s, %s)
                """,
                (c2_id, std1_id, 5, 'Prompt response and clean resolution.'),
            )

            # Complaint 3: Pending Sanitation issue
            cursor.execute(
                """
                INSERT INTO Complaints
                    (UserID, CategoryID, Title, Description, Location, Priority, Status, ImageAttachmentURL)
                VALUES
                    (%s, %s, %s, %s, %s, 'Medium', 'Pending', NULL)
                """,
                (
                    std1_id,
                    cat_map.get('Sanitation', 2),
                    "Water Pressure Drop on 3rd Floor Washrooms",
                    "Low water pressure during morning hours between 7 AM and 9 AM in the west-wing washroom.",
                    "Hostel Block, 3rd Floor West",
                ),
            )
            c3_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO ComplaintTimeline
                    (ComplaintID, UpdatedByUserID, PreviousStatus, NewStatus, Remarks)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (c3_id, std1_id, None, 'Pending', 'Ticket logged. Awaiting plumbing supervisor allocation.'),
            )

            print("[+] Sample complaints, timelines, and feedback seeded.")

        conn.commit()
        print("\n[SUCCESS] CampusCareDB initialization check complete.")

    except Error as e:
        if conn and conn.is_connected():
            conn.rollback()
        print(f"[-] Error during MySQL initialization: {e}")
        sys.exit(1)
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


if __name__ == '__main__':
    init_database()
