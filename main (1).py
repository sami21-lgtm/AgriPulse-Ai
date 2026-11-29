"""AgriPulse AI backend.

Run:   python main.py          (or: uvicorn main:app --reload)
Open:  http://localhost:8000

Endpoints the web app (index.html) calls:
  GET  /api/v1/health
  POST /api/v1/diagnose-crop   (multipart: image, audio, text_query, lat, lon, district, save)
  GET  /api/v1/outbreaks
  POST /api/v1/ussd            (form: text)

Without GEMINI_API_KEY it runs in demo mode (keyword matching on kb.json).
"""
import base64
import json
import math
import os
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Optional

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv is optional
    pass

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

# same rules as the web app
RADIUS_KM = 5
MIN_FARMS = 4
WINDOW_S = 14 * 86400
USSD_ALERT_WINDOW_S = 7 * 86400

KB = json.loads((ROOT / "kb.json").read_text(encoding="utf-8"))
KB_BY_ID = {d["id"]: d for d in KB}

REPORTS_FILE = ROOT / "reports.json"
_lock = threading.Lock()


# ----------------------------------------------------------------- storage
def load_reports() -> list:
    if not REPORTS_FILE.exists():
        return []
    try:
        return json.loads(REPORTS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save_reports(reports: list) -> None:
    REPORTS_FILE.write_text(json.dumps(reports, ensure_ascii=False), encoding="utf-8")


# ----------------------------------------------------------------- helpers
def hav(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def recent(reports: list, now: Optional[float] = None) -> list:
    now = now or time.time()
    return [r for r in reports if now - r["ts"] <= WINDOW_S]


def farms_near(reports: list, disease_id: str, lat: float, lon: float, now: Optional[float] = None) -> set:
    return {
        r["farm_id"]
        for r in recent(reports, now)
        if r["disease_id"] == disease_id and hav(lat, lon, r["lat"], r["lon"]) <= RADIUS_KM
    }


def compute_alerts(reports: list) -> list:
    alerts = []
    for r in recent(reports):
        near = farms_near(reports, r["disease_id"], r["lat"], r["lon"])
        if len(near) < MIN_FARMS:
            continue
        if any(a["disease_id"] == r["disease_id"] and hav(a["lat"], a["lon"], r["lat"], r["lon"]) <= RADIUS_KM for a in alerts):
            continue
        alerts.append(
            {
                "disease_id": r["disease_id"],
                "lat": r["lat"],
                "lon": r["lon"],
                "farms": len(near),
                "ts": r["ts"],
                "name": KB_BY_ID.get(r["disease_id"], {}).get("name", {"bn": r["disease_id"], "en": r["disease_id"]}),
            }
        )
    return alerts


def tokens(text: str) -> set:
    return set(re.findall(r"[\w\u0980-\u09FF]+", (text or "").lower()))


def retrieve(text: str) -> list:
    """Keyword retrieval: returns [(score, disease), ...] best first."""
    low = (text or "").lower()
    toks = tokens(text)
    scored = []
    for d in KB:
        if d["id"] == "healthy":
            continue
        score = 0
        for k in d.get("keywords", []):
            kl = k.lower()
            if kl in low or (kl in toks):
                score += 1
        if score:
            scored.append((score, d))
    scored.sort(key=lambda x: -x[0])
    return scored


def build_diagnosis(disease_id: str, confidence: float) -> dict:
    d = KB_BY_ID[disease_id]
    return {
        "disease_id": disease_id,
        "crop": d["crop"],
        "name": d["name"],
        "severity": d.get("severity", "medium"),
        "confidence": round(confidence, 2),
        "symptoms": d["symptoms"],
        "organic": d["organic"],
        "chemical": d["chemical"],
    }


# ----------------------------------------------------------------- Gemini (optional)
def gemini_diagnose(text: str, image: Optional[tuple], audio: Optional[tuple]) -> dict:
    """image/audio are (mime, bytes). Returns {disease_id, confidence, transcript}."""
    options = "\n".join(f"- {d['id']}: {d['name']['en']} ({d['crop']['en']})" for d in KB)
    prompt = (
        "You are a crop disease assistant for farmers in Bangladesh. "
        "Pick the single best match from this list and answer ONLY with JSON "
        '{"disease_id": "<id>", "confidence": <0..1>, "transcript": "<what the farmer said, if audio>"}.\n'
        "Use disease_id \"healthy\" if the plant looks fine.\n" + options
    )
    parts = [{"text": prompt}]
    if text:
        parts.append({"text": "Farmer's description: " + text})
    for item in (image, audio):
        if item:
            parts.append({"inline_data": {"mime_type": item[0], "data": base64.b64encode(item[1]).decode()}})
    body = json.dumps(
        {"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}}
    ).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
        data=body,
        headers={"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY},
    )
    with urllib.request.urlopen(req, timeout=40) as resp:
        data = json.loads(resp.read().decode())
    raw = data["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip())


# ----------------------------------------------------------------- app
app = FastAPI(title="AgriPulse AI")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "ai": "gemini" if GEMINI_API_KEY else "demo", "voice": bool(GEMINI_API_KEY)}


@app.post("/api/v1/diagnose-crop")
async def diagnose_crop(
    image: Optional[UploadFile] = File(None),
    audio: Optional[UploadFile] = File(None),
    text_query: str = Form(""),
    lat: Optional[float] = Form(None),
    lon: Optional[float] = Form(None),
    district: str = Form(""),
    save: bool = Form(False),
):
    warnings = []
    img = aud = None
    if image is not None:
        img = (image.content_type or "image/jpeg", await image.read())
    if audio is not None:
        aud = (audio.content_type or "audio/webm", await audio.read())

    mode, transcript = "demo", None
    disease_id, conf = None, 0.3

    if GEMINI_API_KEY and (img or aud or text_query):
        try:
            g = await run_in_threadpool(gemini_diagnose, text_query, img, aud)
            if g.get("disease_id") in KB_BY_ID:
                disease_id, conf = g["disease_id"], float(g.get("confidence", 0.7))
                transcript = g.get("transcript") or None
                mode = "gemini"
            else:
                warnings.append("AI answer was not in the knowledge base; used keyword match.")
        except (urllib.error.URLError, ValueError, KeyError, TimeoutError) as ex:
            warnings.append(f"AI unavailable, used keyword match ({type(ex).__name__}).")

    if disease_id is None:
        hits = retrieve(text_query)
        if hits:
            disease_id, conf = hits[0][1]["id"], min(0.55 + hits[0][0] * 0.05, 0.8)
        elif img:
            pool = [d for d in KB if d["id"] != "healthy"]
            disease_id, conf = pool[(len(img[1]) + len(image.filename or "")) % len(pool)]["id"], 0.5
        else:
            disease_id, conf = "healthy", 0.3

    diagnosis = build_diagnosis(disease_id, conf)
    outbreak = None

    if save and disease_id != "healthy" and lat is not None and lon is not None:
        with _lock:
            reports = load_reports()
            reports.append(
                {
                    "farm_id": "u" + uuid.uuid4().hex[:10],
                    "disease_id": disease_id,
                    "crop": diagnosis["crop"]["en"],
                    "lat": lat,
                    "lon": lon,
                    "district": district,
                    "severity": diagnosis["severity"],
                    "ts": time.time(),
                    "sample": False,
                }
            )
            reports = reports[-5000:]
            save_reports(reports)
            near = farms_near(reports, disease_id, lat, lon)
        if len(near) >= MIN_FARMS:
            outbreak = {"farms": len(near)}

    return {"mode": mode, "transcript": transcript, "diagnosis": diagnosis, "outbreak": outbreak, "warnings": warnings}


@app.get("/api/v1/outbreaks")
def outbreaks():
    with _lock:
        reports = load_reports()
    return {"reports": recent(reports), "alerts": compute_alerts(reports)}


def ussd_text(text: str) -> str:
    p = [x for x in (text or "").split("*") if x]
    if not p:
        return "CON AgriPulse\n1. রোগ জানুন\n2. এলাকার সতর্কতা\n3. কৃষি অফিসার"
    if p[0] == "2":
        with _lock:
            reports = load_reports()
        n = len(compute_alerts([r for r in reports if time.time() - r["ts"] <= USSD_ALERT_WINDOW_S]))
        return f"END গত ৭ দিনে {n}টি মহামারী সতর্কতা আছে। বিস্তারিত ওয়েবসাইটে দেখুন।"
    if p[0] == "3":
        return "END আপনার উপজেলা কৃষি অফিসে যোগাযোগ করুন। কৃষক কল সেন্টার: ১৬১২৩"
    if p[0] != "1":
        return "END ভুল অপশন।"
    crops = []  # unique by Bangla name (same crop can have different English spellings)
    for d in KB:
        if d["id"] != "healthy" and d["crop"]["bn"] not in [c[0] for c in crops]:
            crops.append((d["crop"]["bn"], d["crop"]["en"]))
    if len(p) == 1:
        return "CON ফসল বাছাই করুন\n" + "\n".join(f"{i + 1}. {c[0]}" for i, c in enumerate(crops))
    if not p[1].isdigit() or not 1 <= int(p[1]) <= len(crops):
        return "END ভুল অপশন।"
    crop_bn = crops[int(p[1]) - 1][0]
    ds = [d for d in KB if d["crop"]["bn"] == crop_bn and d["id"] != "healthy"]
    if len(p) == 2:
        return "CON সমস্যা বাছাই করুন\n" + "\n".join(f"{i + 1}. {d['name']['bn']}" for i, d in enumerate(ds))
    if not p[2].isdigit() or not 1 <= int(p[2]) <= len(ds):
        return "END ভুল অপশন।"
    d = ds[int(p[2]) - 1]
    return f"END {d['name']['bn']}\nজৈব: {d['organic']['bn'].split('।')[0]}।\nরাসায়নিকের আগে কৃষি অফিসারের পরামর্শ নিন।"


@app.post("/api/v1/ussd")
def ussd(text: str = Form("")):
    return PlainTextResponse(ussd_text(text))


# ----------------------------------------------------------------- serve the web app
# Only these files are public (main.py, .env and reports.json are NOT served).
def _file(name: str, media: Optional[str] = None):
    return FileResponse(ROOT / name, media_type=media)


@app.get("/")
@app.get("/index.html")
def index():
    return _file("index.html")


@app.get("/sw.js")
def sw():
    return _file("sw.js", "application/javascript")


@app.get("/manifest.webmanifest")
def manifest():
    return _file("manifest.webmanifest", "application/manifest+json")


@app.get("/icon.svg")
def icon():
    return _file("icon.svg", "image/svg+xml")


@app.get("/kb.json")
def kb_json():
    return _file("kb.json", "application/json")


app.mount("/icons", StaticFiles(directory=ROOT / "icons"), name="icons")
app.mount("/platform-modes", StaticFiles(directory=ROOT / "platform-modes"), name="platform-modes")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")), reload=False)
