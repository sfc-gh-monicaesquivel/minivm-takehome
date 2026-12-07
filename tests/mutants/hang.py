"""Never finish in time (60 s); ./evaluate must kill it."""
import time
from _common import run

run(lambda text, schema: (time.sleep(60), text)[1])
