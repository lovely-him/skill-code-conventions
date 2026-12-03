"""靶场用的违规样例：凭据写成字面量。"""

DB_PASSWORD = "hunter2"
API_TOKEN: str = "abc123"


def connect():
    return f"mysql://root:{DB_PASSWORD}@localhost/db"
