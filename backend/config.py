"""
CampusCare Configuration Module
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Base directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env file
load_dotenv(BASE_DIR / '.env')


class Config:
    BASE_DIR = BASE_DIR

    # Flask & Security
    SECRET_KEY = os.getenv('SECRET_KEY', 'campuscare_jwt_production_secret_key_default')
    JWT_EXPIRATION_HOURS = int(os.getenv('JWT_EXPIRATION_HOURS', 24))
    PORT = int(os.getenv('PORT', 5000))
    DEBUG = os.getenv('DEBUG', 'True').lower() in ('true', '1', 'yes')

    # Database Engine Selection ('mysql' default, 'sqlite' optional for Render fallback)
    DATABASE_ENGINE = os.getenv('DATABASE_ENGINE', 'mysql').strip().lower()

    # MySQL 8.0+ Configuration (loaded from .env)
    DB_HOST = os.getenv('DB_HOST') or os.getenv('MYSQL_HOST') or '127.0.0.1'
    DB_PORT = int(os.getenv('DB_PORT') or os.getenv('MYSQL_PORT') or 3306)
    DB_NAME = os.getenv('DB_NAME') or os.getenv('MYSQL_DB') or 'CampusCareDB'
    DB_USER = os.getenv('DB_USER') or os.getenv('MYSQL_USER') or 'root'
    DB_PASSWORD = os.getenv('DB_PASSWORD') if os.getenv('DB_PASSWORD') is not None else (os.getenv('MYSQL_PASSWORD') or '')

    # College domain validation
    ALLOWED_EMAIL_DOMAIN = os.getenv('ALLOWED_EMAIL_DOMAIN', 'kiet.edu').strip().lower()

    # Email & SMTP Notifications
    MAIL_SERVER = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
    MAIL_PORT = int(os.getenv('MAIL_PORT', 587))
    MAIL_USE_TLS = os.getenv('MAIL_USE_TLS', 'True').lower() in ('true', '1', 'yes')
    MAIL_USERNAME = os.getenv('MAIL_USERNAME', '')
    MAIL_PASSWORD = os.getenv('MAIL_PASSWORD', '')
    MAIL_DEFAULT_SENDER = os.getenv('MAIL_DEFAULT_SENDER', 'CampusCare Grievance Cell <notifications@kiet.edu>')
    ADMIN_NOTIFICATION_EMAIL = os.getenv('ADMIN_NOTIFICATION_EMAIL', 'admin@kiet.edu')

    # File uploads (Images & Short Video Clips)
    _upload_env = os.getenv('UPLOAD_FOLDER', '').strip()
    if _upload_env:
        _upload_path = Path(_upload_env)
        UPLOAD_FOLDER = _upload_path if _upload_path.is_absolute() else (BASE_DIR / _upload_path)
    else:
        UPLOAD_FOLDER = BASE_DIR / 'backend' / 'uploads'

    MAX_CONTENT_LENGTH = int(os.getenv('MAX_CONTENT_LENGTH', 25 * 1024 * 1024))  # 25 MB fallback
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif', 'mp4', 'webm', 'mov', 'avi'}

    @classmethod
    def get_mysql_config(cls, include_database=True):
        """Return connection keyword arguments for mysql.connector.connect()."""
        cfg = {
            'host': cls.DB_HOST,
            'port': cls.DB_PORT,
            'user': cls.DB_USER,
            'password': cls.DB_PASSWORD,
            'charset': 'utf8mb4',
            'collation': 'utf8mb4_unicode_ci',
            'autocommit': False,
        }
        if include_database:
            cfg['database'] = cls.DB_NAME
        return cfg
