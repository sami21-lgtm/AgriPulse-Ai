# AgriPulse AI

Crop disease help, weather, market and outbreak map for farmers in Bangladesh.
A single-page web app (`index.html`) plus a small optional Python backend (`main.py`).

The web app works **without** the backend (demo mode, everything in the browser).
With the backend running it also uses AI diagnosis, a shared outbreak map and USSD.

## Platform modes
A bar at the top lets the user pick **Auto | PC | Android | Apple**.
Each mode changes the look **and** the layout (phone layout with bottom tab bar, or desktop layout with sidebar).
Auto picks the mode from the device. Reusable code is in `platform-modes/`.

## Project files
| File | What it is |
|---|---|
| `index.html` | The whole web app |
| `main.py` | FastAPI backend (health, diagnose-crop, outbreaks, ussd) and file server |
| `kb.json` | Disease knowledge base (46 entries, Bangla + English) |
| `manifest.webmanifest`, `sw.js`, `icon.svg`, `icons/` | Installable app (PWA) and offline support |
| `platform-modes/` | PC / Android / Apple mode code, with its own README and demo |
| `requirements.txt` | Python packages |
| `.env.example` | Settings template. Copy to `.env` |

## Run only the web app
Open `index.html`, or on GitHub Pages: Settings, Pages, branch `main`, folder `/ (root)`.

## Run with the backend
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows   (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # Mac/Linux: cp .env.example .env
python main.py
```
Open http://localhost:8000. Add `GEMINI_API_KEY` in `.env` for AI diagnosis; without it the backend uses keyword matching.

## API
- `GET  /api/v1/health`
- `POST /api/v1/diagnose-crop` (image, audio, text_query, lat, lon, district, save)
- `GET  /api/v1/outbreaks`
- `POST /api/v1/ussd` (text)

An outbreak alert appears when 4 or more different farms report the same disease within 5 km in 14 days.

## Note
GitHub Pages only serves static files, so the backend needs another host (for example Render). Never commit `.env`.
