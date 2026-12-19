import os
import threading
import urllib.request

import swisseph as swe

EPHE_DIR = os.environ.get("SE_EPHE_PATH", "/tmp/ephe")
CORE_URL = "https://raw.githubusercontent.com/aloistr/swisseph/master/ephe/"
AST_URL = "https://ephe.scryr.io/ephe/"
# Planets, Moon and main asteroids (Ceres, Pallas, Juno, Vesta), 1800-2400
CORE_FILES = ["sepl_18.se1", "semo_18.se1", "seas_18.se1"]

_lock = threading.Lock()


def _fetch(url, dest):
    if os.path.exists(dest):
        return True
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    try:
        with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        os.replace(tmp, dest)
        return True
    except Exception as e:
        print(f"ephemeris download failed: {url}: {e}", flush=True)
        if os.path.exists(tmp):
            os.remove(tmp)
        return False


def use_path():
    # the Swiss Ephemeris path is per-thread, and FastAPI runs handlers in a thread pool
    swe.set_ephe_path(EPHE_DIR)


def asteroid_path(number):
    return f"ast{number // 1000}/se{number:05d}s.se1"


def ensure_asteroid(number):
    """Download the 1500-2099 file for one numbered asteroid if missing."""
    use_path()
    if number <= 4:
        return True  # inside seas_18.se1
    rel = asteroid_path(number)
    with _lock:
        return _fetch(AST_URL + rel, os.path.join(EPHE_DIR, rel))


def setup(numbers=()):
    os.makedirs(EPHE_DIR, exist_ok=True)
    swe.set_ephe_path(EPHE_DIR)
    for name in CORE_FILES:
        _fetch(CORE_URL + name, os.path.join(EPHE_DIR, name))
    for n in numbers:
        ensure_asteroid(n)


NAMES_FILE = os.path.join(EPHE_DIR, "seasnam.txt")


def ensure_names():
    """Number-to-name list of all named numbered asteroids (about 16 MB)."""
    with _lock:
        return _fetch(CORE_URL + "seasnam.txt", NAMES_FILE)


def iter_names():
    """Yield (number, name) in number order, streaming the file."""
    with open(NAMES_FILE, encoding="utf-8", errors="replace") as f:
        for line in f:
            num, _, name = line.strip().partition(" ")
            if num.isdigit() and name.strip():
                yield int(num), name.strip()
