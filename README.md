# 🚆 AI-Powered Rail Complaint Intelligence System
### Indian Railways · Ministry of Railways, Government of India

A full-stack AI system for intelligent railway complaint categorization, severity detection, and pattern analysis — with a React frontend and a Python + Node.js backend.

---

## ✨ Features

- **7 Pages**: Landing → Login → Signup → Dashboard → Complaints → Input → Output
- **AI Pipeline**: Auto-categorization, TF-IDF similarity, severity detection, cluster pattern analysis
- **Interactive Dashboard**: 6 stat cards with animated counters + 4 Recharts visualizations
- **Advanced Filters**: Category, severity, date, and free-text search
- **Animated Train**: SVG train with CSS keyframe animation on the landing page
- **Black & White Theme**: Strict enterprise aesthetic with red/yellow/green severity colors
- **Responsive**: Works on mobile, tablet, and desktop
- **Collapsible Sidebar**: Icon-only mode for compact navigation
- **Supabase / SQLite**: Pluggable cloud or local database backends

---

## 📁 Folder Structure

```
rail-complaint-system/
├── backend/                          ← Node.js + Python API server
│   ├── server-supabase.js            ← Main Express server (Supabase)
│   ├── server.js                     ← Legacy Express server (SQLite)
│   ├── supabase-config.js            ← Supabase client init & DB setup
│   ├── supabase_client.py            ← Python Supabase client
│   ├── api.py                        ← FastAPI complaint intelligence API
│   ├── pattern_api.py                ← FastAPI pattern detection endpoints
│   ├── pattern_router.py             ← Pattern route handlers
│   ├── run_pipeline.py               ← End-to-end pipeline runner
│   ├── setup-check.py                ← Environment/dependency checker
│   ├── requirements.txt              ← Python dependencies
│   ├── package.json                  ← Node.js backend dependencies
│   ├── .env                          ← Environment variables (local, git-ignored)
│   ├── .env.example                  ← Environment variables template
│   ├── supabase-schema.sql           ← Full Supabase schema
│   ├── supabase-schema-simple.sql    ← Simplified schema
│   ├── rail_complaints.db            ← SQLite database (auto-generated)
│   ├── scripts/
│   │   ├── backend_engine.py         ← Core ML engine
│   │   ├── categorize_complaints.py  ← Category classifier
│   │   ├── cluster_interpreter.py    ← Cluster label generator
│   │   ├── complaint_intelligence_layer.py
│   │   ├── convert_to_twitter_format.py
│   │   ├── extract_and_convert_sql_complaints.py
│   │   ├── pattern_engine.py         ← Clustering & pattern detection
│   │   ├── pattern_intelligence.py   ← Risk scoring & trend analysis
│   │   ├── recurring_issue_detector.py
│   │   ├── severity_detection.py     ← ML severity model
│   │   └── severity_detection_rulebased.py
│   ├── finetune/
│   │   ├── model.safetensors         ← Fine-tuned model weights
│   │   ├── config.json
│   │   ├── tokenizer.json
│   │   ├── tokenizer_config.json
│   │   └── run_model.py
│   └── data/
│       ├── raw/                      ← Source SQL dump & CSVs
│       ├── intermediate/             ← Processed intermediate files
│       └── output/                   ← Final output datasets
│
├── frontend/                         ← React application
│   ├── public/
│   │   └── index.html
│   ├── src/
│   │   ├── components/
│   │   │   ├── Navbar.jsx            ← Top navigation bar
│   │   │   ├── Footer.jsx            ← Footer with branding
│   │   │   ├── Sidebar.jsx           ← Collapsible sidebar nav
│   │   │   ├── Toast.jsx             ← Notification toasts
│   │   │   ├── StatCard.jsx          ← Animated stat cards
│   │   │   ├── ComplaintCard.jsx     ← Individual complaint cards
│   │   │   ├── ChartTooltip.jsx      ← Custom Recharts tooltip
│   │   │   ├── LocationMap.jsx       ← Leaflet map component
│   │   │   └── TrainAnimation.jsx    ← SVG animated train
│   │   ├── pages/
│   │   │   ├── LandingPage.jsx       ← Hero with train animation
│   │   │   ├── LoginPage.jsx         ← Authentication
│   │   │   ├── SignupPage.jsx        ← Registration
│   │   │   ├── DashboardPage.jsx     ← Main analytics dashboard
│   │   │   ├── ComplaintsPage.jsx    ← Filterable complaint list
│   │   │   ├── InputPage.jsx         ← Submit new complaint
│   │   │   └── OutputPage.jsx        ← AI analysis results
│   │   ├── contexts/
│   │   │   ├── AuthContext.jsx       ← Auth state & JWT handling
│   │   │   └── ThemeContext.jsx      ← Dark/light theme toggle
│   │   ├── services/
│   │   │   └── apiService.js         ← HTTP client for backend API
│   │   ├── data/
│   │   │   ├── complaints.js         ← Mock complaint records
│   │   │   └── chartData.js          ← Mock chart data & stats
│   │   ├── utils/
│   │   │   └── helpers.js            ← Utility functions
│   │   ├── App.jsx                   ← Root router
│   │   ├── index.js                  ← Entry point
│   │   └── index.css                 ← Global styles + Tailwind
│   ├── tailwind.config.js
│   ├── postcss.config.js
│   └── package.json                  ← React-only dependencies
│
├── package.json                      ← Root orchestrator scripts
├── .gitignore
├── README.md                         ← This file
├── README-DATABASE.md
├── SUPABASE-SETUP.md
└── SUPABASE-INTEGRATION-SUMMARY.md
```

---

## 🚀 Quick Start

### Prerequisites
- Node.js 18+
- Python 3.9+
- npm or yarn

### 1. Install Dependencies

```bash
# Install all at once from the root
npm run install:all

# Or individually:
cd backend && npm install
cd frontend && npm install

# Python dependencies
cd backend && pip install -r requirements.txt
```

### 2. Configure Environment

```bash
# Copy the environment template
cp backend/.env.example backend/.env

# Edit backend/.env and add your credentials:
# SUPABASE_URL, SUPABASE_ANON_KEY, JWT_SECRET, PORT, etc.
```

### 3. Start the Backend

```bash
# Node.js server — Supabase (from root)
npm run start:backend

# Node.js server — SQLite (no cloud setup needed)
cd backend && npm run start:sqlite

# Python FastAPI server
cd backend && uvicorn api:app --reload --port 8000
```

### 4. Start the Frontend

```bash
# From root
npm run start:frontend

# Or directly
cd frontend && npm start
```

| Service | URL |
|---|---|
| React app | http://localhost:3000 |
| Node.js API | http://localhost:5000 |
| Python FastAPI | http://localhost:8000 |

### Build for Production

```bash
npm run build:frontend
# or
cd frontend && npm run build
```

---

## 🛠 Tech Stack

### Frontend
| Technology | Purpose |
|---|---|
| React 18 | UI framework |
| Tailwind CSS | Styling |
| Recharts | Charts (Pie, Line, Bar, Scatter) |
| React Leaflet | Interactive map |
| React Router v7 | Client-side routing |
| GSAP | Animations |

### Backend — Node.js
| Technology | Purpose |
|---|---|
| Express.js | REST API server |
| Supabase | Cloud PostgreSQL database |
| SQLite3 | Local database (fallback) |
| bcryptjs | Password hashing |
| jsonwebtoken | JWT authentication |

### Backend — Python
| Technology | Purpose |
|---|---|
| FastAPI | AI/ML REST API |
| scikit-learn | TF-IDF categorization & clustering |
| pandas | Data processing pipeline |
| Transformers | Fine-tuned complaint classifier |

---

## 🗄️ Database Options

### Option 1: Supabase (Cloud PostgreSQL) ⭐ Recommended

```bash
# 1. Create a project at https://supabase.com
# 2. Run backend/supabase-schema.sql in the Supabase SQL editor
# 3. Add credentials to backend/.env
# 4. cd backend && npm start
```

📚 **[Full Supabase setup guide →](SUPABASE-SETUP.md)**

### Option 2: SQLite (Local — no setup needed)

```bash
cd backend && npm run start:sqlite
```

Uses `server.js` with a local `rail_complaints.db` file auto-created on first run.

---

## 🔢 Data Pipeline

Run the full ML pipeline from raw SQL dump to processed analytics output:

```bash
cd backend
python run_pipeline.py
```

Individual scripts in `backend/scripts/` can also be run standalone — each file's header documents its inputs/outputs.

---

## 🎨 Design Decisions

- **Strict Black & White** — Professional government analytics aesthetic
- **IBM Plex Mono** — Monospaced font for data-dense UI
- **Playfair Display** — Serif font for headings
- **Red / Yellow / Green** — Only reserved for severity indicators
- **CSS Grid overlays** — Subtle texture without distracting from data

---

## 📝 Notes

- Frontend mock data is available for offline/demo use (no backend required)
- The train animation loops infinitely on the landing page
- Sidebar collapses to icon-only mode on smaller screens
- JWT tokens are stored in `localStorage` for session persistence
