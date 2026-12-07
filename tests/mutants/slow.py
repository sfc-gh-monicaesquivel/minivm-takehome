"""Take 2 seconds (limit: 1 second per program)."""
import time
from _common import run

run(lambda text, schema: (time.sleep(2), text)[1])
