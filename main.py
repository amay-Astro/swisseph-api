import os
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
import swisseph as swe

import ephe
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

app = FastAPI()


@app.on_event("startup")
def download_ephemeris():
    ephe.setup(v for v in ASTEROIDS.values() if v != 1181)
    ephe.ensure_names()

ASTEROIDS = {
    "Ceres": 1, "Pallas": 2, "Juno": 3, "Vesta": 4, "Astraea": 5,
    "Hebe": 6, "Iris": 7, "Flora": 8, "Metis": 9, "Hygiea": 10,
    "Chiron": 2060, "Apollo": 1862, "Aphrodite": 1388, "Ares": 1143,
    "Athena": 881, "Artemis": 105, "Hera": 103, "Persephone": 399,
    "Zeus": 5731, "Medusa": 149, "Icarus": 1566, "Chaos": 19521,
    "Chariklo": 10199, "Lilith": 1181, "Eros": 433, "Amor": 1221,
    "Pandora": 55, "Sappho": 80, "Circe": 34, "Kassandra": 114,
    "Niobe": 71, "Nemesis": 128, "Karma": 3811, "Nessus": 7066,
    "Pholus": 5145, "Atlantis": 1198, "Orpheus": 3361, "Eurydice": 75,
    "Lachesis": 120, "Psyche": 16, "Fortuna": 19, "Eunomia": 15,
}

SIGNS = ["Aries","Taurus","Gemini","Cancer","Leo","Virgo",
         "Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces"]

class BirthData(BaseModel):
    year: int
    month: int
    day: int
    hour: float
    minute: float
    lat: float
    lon: float
    tz_offset_minutes: int

class CatalogRequest(BirthData):
    start_number: int = 1
    count: int = 50
    name_starts_with: Optional[str] = None
    named_only: bool = True  # skip provisional designations like '2019 FG19'


def get_sign_degree(lon):
    sign_idx = int(lon / 30)
    degree = lon % 30
    return SIGNS[sign_idx], round(degree, 4)

def get_house(lon, cusps):
    for i in range(11):
        start = cusps[i]
        end = cusps[i+1]
        if start <= end:
            if start <= lon < end:
                return i + 1
        else:
            if lon >= start or lon < end:
                return i + 1
    return 12

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/asteroids")
def calc_asteroids(data: BirthData):
    ut_hour = data.hour + data.minute/60 - data.tz_offset_minutes/60
    ephe.use_path()
    jd = swe.julday(data.year, data.month, data.day, ut_hour)
    cusps, ascmc = swe.houses(jd, data.lat, data.lon, b'P')
    results = []
    for name, asteroid_id in ASTEROIDS.items():
        try:
            if asteroid_id == 1181:
                pos, _ = swe.calc_ut(jd, swe.MEAN_APOG)
            else:
                ephe.ensure_asteroid(asteroid_id)
                pos, _ = swe.calc_ut(jd, swe.AST_OFFSET + asteroid_id)
            lon = pos[0]
            sign, degree = get_sign_degree(lon)
            house = get_house(lon, list(cusps))
            results.append({
                "name": name,
                "longitude": round(lon, 4),
                "sign": sign,
                "degree": degree,
                "house": house
            })
        except Exception as e:
            print(f"{name} ({asteroid_id}) failed: {e}", flush=True)
    results.sort(key=lambda x: x["name"])
    return {"asteroids": results}


@app.post("/asteroids/catalog")
def catalog(data: CatalogRequest):
    """Numbered asteroids in number order (Ceres = 1 first), starting at
    start_number. name_starts_with keeps only names with that prefix
    (alphabetical browsing). Page with next_start_number."""
    count = max(1, min(data.count, 200))
    prefix = (data.name_starts_with or "").lower()
    picked = []
    next_start = None
    for num, name in ephe.iter_names():
        if num < data.start_number or not name.lower().startswith(prefix):
            continue
        if data.named_only and any(c.isdigit() for c in name):
            continue
        if len(picked) == count:
            next_start = num
            break
        picked.append((num, name))

    ephe.use_path()
    ut_hour = data.hour + data.minute/60 - data.tz_offset_minutes/60
    jd = swe.julday(data.year, data.month, data.day, ut_hour)
    cusps, _ = swe.houses(jd, data.lat, data.lon, b'P')
    cusps = list(cusps)

    def one(item):
        num, name = item
        try:
            if not ephe.ensure_asteroid(num):
                return {"number": num, "name": name, "error": "ephemeris file unavailable"}
            ephe.use_path()
            pos, _ = swe.calc_ut(jd, swe.AST_OFFSET + num)
            sign, degree = get_sign_degree(pos[0])
            return {"number": num, "name": name, "longitude": round(pos[0], 4),
                    "sign": sign, "degree": degree, "house": get_house(pos[0], cusps)}
        except Exception as e:
            return {"number": num, "name": name, "error": str(e)}

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(one, picked))
    return {"asteroids": results, "next_start_number": next_start}


@app.get("/asteroids/named")
def named_asteroids(format: str = "json"):
    """All named numbered asteroids (number and name), no date needed.
    Add ?format=csv for a downloadable file."""
    ephe.ensure_names()
    rows = [(n, name) for n, name in ephe.iter_names()
            if not any(c.isdigit() for c in name)]
    if format == "csv":
        body = "number,name\n" + "\n".join(f"{n},{name}" for n, name in rows) + "\n"
        return Response(body, media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=named_asteroids.csv"})
    return {"count": len(rows), "asteroids": [{"number": n, "name": name} for n, name in rows]}


class FindRequest(BirthData):
    number: int


@app.post("/asteroid/position")
def asteroid_position(data: FindRequest):
    """Where one named asteroid was at the moment of birth."""
    names = {n: nm for n, nm in ephe.iter_names()}
    if data.number not in names:
        raise HTTPException(404, "Unknown asteroid number")
    if not ephe.ensure_asteroid(data.number):
        raise HTTPException(503, "Ephemeris file for this asteroid is unavailable")
    ephe.use_path()
    ut_hour = data.hour + data.minute/60 - data.tz_offset_minutes/60
    jd = swe.julday(data.year, data.month, data.day, ut_hour)
    try:
        cusps, _ = swe.houses(jd, data.lat, data.lon, b'P')
        pos, _ = swe.calc_ut(jd, swe.AST_OFFSET + data.number)
    except Exception as e:
        raise HTTPException(400, f"Cannot calculate (dates must be 1500-2099): {e}")
    sign, degree = get_sign_degree(pos[0])
    return {"number": data.number, "name": names[data.number],
            "longitude": round(pos[0], 4), "sign": sign, "degree": degree,
            "house": get_house(pos[0], list(cusps))}


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(os.path.join(os.path.dirname(__file__), "index.html"))
