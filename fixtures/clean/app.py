"""靶场用的合格样例：凭据只从环境变量来。"""

import os

DB_PASSWORD = os.environ["DB_PASSWORD"]


def connect():
    return f"mysql://root:{DB_PASSWORD}@localhost/db"
