# Almirah 👗🤖

**Photograph your clothes once, and get outfit suggestions every morning based on the weather, your plans, and what you haven't worn lately.**

Almirah is an AI-powered wardrobe stylist built for Indian life: kurtas, sarees and ethnic wear alongside western clothes; occasions like office, college, weddings, pujas and festivals; and weather from Delhi summers to smoggy winters.

> Status: 🚧 Early development (closet, AI tagging, background removal and daily outfit suggestions working)

---

## ✨ Features

### MVP
- **Add clothes** – snap a photo; the background is removed and AI tags the item (type, colour, pattern, fabric, formality, season, ethnic/western).
- **Digital closet** – browse and filter your wardrobe.
- **Daily outfit suggestions** – 2–3 outfits based on weather, occasion and recent wear.
- **Feedback** – like, dislike or "wore this" to improve suggestions.
- **Occasion mode** – "Wedding on Saturday, what should I wear?"

### Planned
- Outfit calendar and wear history
- Wardrobe gap analysis ("a white shirt would unlock 12 new outfits")
- Packing lists for trips
- Shopping suggestions that match what you already own
- Shareable outfit cards for Instagram / WhatsApp
- Virtual try-on (long term)

---

## 🧠 How the AI works

1. **Item understanding**
   - Background removal (rembg)
   - Vision model (Gemini by default, Claude optional) returns structured JSON tags
   - Image embeddings stored in PostgreSQL with pgvector for similarity and matching
2. **Outfit generation (hybrid)**
   - Rules filter: weather, occasion formality, recently worn items, required pieces
   - Scoring: colour harmony, style consistency, personal preference history
   - LLM picks the best 2–3 combinations and explains why
3. **Learning from feedback**
   - Likes, dislikes and worn logs adjust each user's scoring weights

---

## 🛠️ Tech stack

| Layer | Choice |
|---|---|
| Frontend | React (mobile-first PWA) |
| Backend | Django REST Framework |
| Database | PostgreSQL + pgvector |
| Image storage | AWS S3 |
| AI | Google Gemini (default) or Anthropic Claude, rembg |
| Weather | Weather API (e.g. OpenWeatherMap) |
| Background jobs | Celery + Redis |
| Deployment | Docker on AWS |

---

## 🗂️ Data model (simplified)

- **User** – profile, city, style preferences, comfort notes
- **Item** – image URLs, tags, embedding, times worn, last worn date
- **Outfit** – set of items, occasion, weather when suggested
- **Feedback** – liked / disliked / worn, with date
- **Event** – upcoming occasions for occasion mode

---

## 🗺️ Roadmap

- [ ] **Phase 0 – Validate (Week 1):** user interviews; manual WhatsApp outfit test with 5 friends
- [x] **Phase 1 – Foundation (Weeks 2–3):** project setup, upload → background removal → AI tagging pipeline, closet view (login still to do)
- [x] **Phase 2 – Core magic (Weeks 4–5):** weather integration, outfit generation, daily suggestions, "wear this" logging (like/dislike feedback still to do)
- [ ] **Phase 3 – Private beta (Weeks 6–8):** 20–30 users, occasion mode, wear history, onboarding fixes
- [ ] **Phase 4 – Improve & grow (Weeks 9–12):** personalization, gap analysis, packing lists, shareable cards
- [ ] **Phase 5 – Monetization (Month 4+):** free tier + premium plan

### Key metrics
- Onboarding completion (% of users adding 15+ items)
- Suggestion acceptance (% of outfits liked or worn)
- Weekly active users
- 4-week retention

---

## 📁 Project structure

```
almirah/
├── backend/            # Django REST API
│   ├── almirah/        # Project settings and URLs
│   ├── items/          # Clothing items, AI tagging, background removal
│   └── outfits/        # Weather, outfit engine, AI stylist
├── frontend/           # React (Vite) mobile-first web app
│   └── src/components/ # Today panel, closet shelves, add sheet
├── docs/               # Design notes and decisions (planned)
└── docker-compose.yml  # PostgreSQL + pgvector, Redis
```

---

## 🚀 Getting started

### Prerequisites
- Python 3.11+
- Node.js 20+
- Docker Desktop (for PostgreSQL + pgvector and Redis), optional for a first run

### 1. Start the database (optional)
```bash
docker compose up -d
```
Skip this and leave `POSTGRES_DB` empty in `backend/.env` to use SQLite instead.

### 2. Backend (Django REST API)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser   # optional, for /admin
python manage.py runserver
```
API: http://localhost:8000/api/ · Health check: http://localhost:8000/api/health/ · Admin: http://localhost:8000/admin/

**AI tagging:** get a free Gemini API key at https://aistudio.google.com/apikey and set `GEMINI_API_KEY` in `backend/.env`. Uploaded photos are then tagged automatically (name, type, style, colours, pattern, fabric, formality, seasons). To use Claude instead, set `AI_PROVIDER=anthropic` and `ANTHROPIC_API_KEY`. With no key, uploads still work and you tag items yourself.

**Background removal:** runs on your machine with [rembg](https://github.com/danielgatis/rembg), no key needed. The first upload downloads the model (~176 MB, to `~/.u2net/`), so it takes a minute; after that each photo takes about a second. The original photo is always kept, and each item can switch between cut-out and original. Turn it off with `BG_REMOVAL=False`.

Run tests: `python manage.py test`

### 3. Frontend (React + Vite)
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
App: http://localhost:5173 (API calls are proxied to Django on port 8000)

### API endpoints
| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/items/?category=top&style=ethnic` | List items, with optional filters |
| POST | `/api/items/` | Add an item (multipart: `image`, `name`, `category`, `style`, ...) |
| GET / PATCH / DELETE | `/api/items/{id}/` | View, edit or remove an item |
| POST | `/api/items/{id}/wore/` | Log that the item was worn today |
| POST | `/api/items/{id}/retag/` | Run AI tagging again (`{"overwrite": true}` replaces your own values) |
| POST | `/api/items/{id}/remove-background/` | Make (or remake) the cut-out photo |
| PATCH | `/api/items/{id}/` with `{"show_original": true}` | Show the original photo instead of the cut-out |
| GET | `/api/outfits/today/?occasion=casual` | Today's outfits for an occasion (`casual`, `office`, `evening`, `festive`) with the weather |
| POST | `/api/outfits/today/` with `{"occasion": "casual"}` | Swap for different outfit ideas |
| POST | `/api/outfits/{id}/wear/` | Wear an outfit: logs every piece as worn today |

**Outfit suggestions:** the engine (`backend/outfits/engine.py`) builds combinations with rules (top + bottom or a one-piece, plus footwear, plus a layer when it's cold), filters by weather and occasion, and scores colour harmony, patterns, style match and how recently each piece was worn. The AI provider then picks the best three and writes the reasons; without a key, the engine picks and writes plain reasons itself. Weather comes from [Open-Meteo](https://open-meteo.com) (free, no key); set `WEATHER_CITY`, `WEATHER_LAT` and `WEATHER_LON` for another city.

---

## 📄 License

TBD
