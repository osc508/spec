#!/bin/sh
# Builds all three programs. TypeScript only needs its packages, because Node
# runs it as it is.
set -e
cd "$(dirname "$0")"
python3 cases/build.py
(cd rust && cargo build --release --locked)
(cd go && go build -o acid-test .)
(cd typescript && npm ci --silent)
