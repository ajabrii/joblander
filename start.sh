#!/bin/sh
# Install what is missing, build the dashboard, and start it.
set -e
cd "$(dirname "$0")"

for tool in python3 npm; do
  command -v "$tool" >/dev/null || { echo "Please install $tool first."; exit 1; }
done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' || { echo "Python 3.12 or newer is needed."; exit 1; }

[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -c 'import playwright' 2>/dev/null || .venv/bin/pip install -q -r requirements.txt

if [ ! -f dashboard/dist/index.html ] || [ -n "$(find dashboard/src dashboard/index.html -newer dashboard/dist/index.html)" ]; then
  (cd dashboard && npm ci --no-fund && npm run build)
fi

exec .venv/bin/python -m joblander dashboard "$@"
