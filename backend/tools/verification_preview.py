"""Generate an inert, synthetic-only local rendering of the authorized workspace."""
from contextlib import contextmanager
from pathlib import Path
import re
from tests.test_verification import flows, presentation

if __name__=="__main__":
    with contextmanager(flows.__wrapped__)() as actors:
        html=presentation(actors)
    html=html.replace("a"*43,"").replace("demo0@example.test","Demo reviewer")
    html=html.replace('"/static/','"../../backend/app/static/')
    html=re.sub(r'<form.*?</form>|<script.*?</script>',"",html,flags=re.S)
    html=re.sub(r'href="/app[^"]*"','href="#"',html)
    html=html.replace("Synthetic hospitalization","Offline synthetic preview")
    out=Path(__file__).resolve().parents[2]/"tmp/verification"
    out.mkdir(exist_ok=True,parents=True)
    (out/"preview.html").write_text(html,encoding="utf8")
    print("Synthetic preview ready")
