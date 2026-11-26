import os
from dotenv import load_dotenv
from datetime import timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
load_dotenv()

def _is_production_env():
    return any([
        os.getenv("FLASK_ENV") == "production",
        os.getenv("RENDER"),
        os.getenv("RAILWAY_ENVIRONMENT"),
        os.getenv("RAILWAY_PUBLIC_DOMAIN"),
        os.getenv("RAILWAY_PROJECT_ID"),
    ])

is_prod = _is_production_env()


def _database_url():
    database_url = os.getenv("DATABASE_URL")
    if database_url and database_url.startswith("mysql://"):
        database_url = database_url.replace("mysql://", "mysql+pymysql://", 1)
    if database_url and database_url.startswith("mysql+pymysql://"):
        parts = urlsplit(database_url)
        query = [
            (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if key.lower() not in {"ssl-mode", "sslmode"}
        ]
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    return database_url

def _engine_options():
    options = {"pool_pre_ping": True, "pool_recycle": 300}
    url = os.getenv("DATABASE_URL", "")
    if "aivencloud.com" in url:
        ca_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ca.pem")
        if os.path.exists(ca_path):
            # Encrypted and verified (use this once ca.pem is in backend/)
            options["connect_args"] = {"ssl": {"ca": ca_path}}
        else:
            # Encrypted, but the server certificate is not verified
            options["connect_args"] = {"ssl": {"check_hostname": False}}
    options.setdefault("connect_args", {})["connect_timeout"] = 10
    return options

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "supersecret")
    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # SSL for Aiven MySQL
    SQLALCHEMY_ENGINE_OPTIONS = _engine_options()

    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "jwtsecret")
    GROQ_API_KEY = os.getenv("GROQ_API_KEY")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(days=7)
    JWT_ACCESS_COOKIE_NAME = "access_token_cookie"
    JWT_COOKIE_SAMESITE = "None" if is_prod else "Lax"
    JWT_TOKEN_LOCATION = ["cookies"]
    JWT_COOKIE_SECURE = is_prod
    JWT_COOKIE_CSRF_PROTECT = False

    # Mail configuration
    MAIL_SERVER = os.getenv("MAIL_SERVER")
    MAIL_PORT = int(os.getenv("MAIL_PORT", 587))
    MAIL_USE_TLS = os.getenv("MAIL_USE_TLS", "True") == "True"
    MAIL_USERNAME = os.getenv("MAIL_USERNAME")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER")
