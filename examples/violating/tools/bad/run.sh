#!/usr/bin/env bash
# 这个入口有两处不合三段式：没有 set -euo pipefail，也没有 main "$@" 收尾。

main() {
    echo "hi"
}
