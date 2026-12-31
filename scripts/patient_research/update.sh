#!/bin/bash
# Refresh tools/patient-research.html: test the rules, fetch new PubMed records, merge them into papers.json.
# Goes back 30 days before the last update, so a skipped week is caught up. Full rebuild: ./update.sh 2000-01-01
set -euo pipefail
cd "$(dirname "$0")"
python3 test_rules.py
since=$(python3 -c "
import datetime, json
last = json.load(open('../../tools/data/patient-research/papers.json'))['about']['updated']
print((datetime.date.today() - datetime.date.fromisoformat(last)).days + 30)")
python3 fulltext.py "${1:-$((since + 90))}" || echo "articles not read this week"
python3 fetch.py "${1:-$since}"
python3 rules.py
python3 feeds.py
python3 projects.py || echo "project pages not checked this week"
python3 studies.py || echo "study registry not read this week: last week's studies stay up"
python3 places.py || echo "university pages not checked this week"
python3 lists.py
python3 updates.py
python3 news.py || echo "news feeds not read this week: last week's headlines stay up"
