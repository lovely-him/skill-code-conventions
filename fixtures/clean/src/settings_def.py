"""靶场用的合格样例：提到了 password，但没有一处把凭据写死。

这些行都是初版检查脚本的误报来源，留着防止回退。
"""

import os

FORM_DEFAULTS = {"password": "placeholder", "token": ""}


def build_parser(parser):
    parser.add_argument("--password", help="登录口令")
    return parser


def read_password():
    return os.environ["DB_PASSWORD"]
