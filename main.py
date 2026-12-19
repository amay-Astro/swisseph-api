rom fastapi import FastAPI
from pydantic import BaseModel
import swisseph as swe

app = FastAPI()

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
    jd = swe.julday(data.year, data.month, data.day, ut_hour)
    cusps, ascmc = swe.houses(jd, data.lat, data.lon, b'P')
    results = []
    for name, asteroid_id in ASTEROIDS.items():
        try:
            if asteroid_id == 1181:
                pos, _ = swe.calc_ut(jd, swe.MEAN_APOG)
            elif asteroid_id >= 10000:
                pos, _ = swe.calc_ut(jd, asteroid_id)
            else:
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
        except Exception:
            pass
    results.sort(key=lambda x: x["name"])
    return {"asteroids": results}
Copy everything from from fastapi all the way down to the last } — then scroll to the bottom of the GitHub page and click the green "Commit changes" button! 🪐

Completed in 12s



