<div align="center">

# 🏋️ Apex

**Your gym, your numbers. Train, log, and understand your progress.**

![Status](https://img.shields.io/badge/status-in%20development-orange)
![Python](https://img.shields.io/badge/Python-3.15+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)

</div>

---

## ⚡ What is Apex?

Apex is a **gym tracker in development**. It helps you log sets, weights, and RPE, track personal records, and follow how your strength and training volume evolve over time.

## 🎯 Planned Features

- 📋 **Exercise catalog** with filters by muscle group and equipment
- 🗂️ **Routines** with planned exercises and sets
- 🔥 **Workout logging** in real time: reps, weight, and RPE per set
- 📈 **History and progress**: max weight and volume per exercise
- 🔐 **Sign-in** with username and password or Google, using `HttpOnly` session cookies
- 📱 **PWA**: install it on your phone and use it at the gym

## 🧱 Stack

| Layer | Current | Planned |
|-------|---------|---------|
| **Backend** | FastAPI · SQLAlchemy · Pydantic · Alembic migrations | API routes for core features |
| **Database** | SQLite configured | PostgreSQL |
| **Frontend** | React · Vite · TypeScript · Tailwind CSS (bootstrap) | React Router · TanStack Query · PWA |
| **Auth** | Username/password · Opaque database-backed sessions | Google OAuth |
| **Tooling** | uv · Ruff · pnpm · oxlint · Docker | — |

## 📁 Structure

- [`backend/`](./backend/README.md) — FastAPI API, database models, migrations, seed catalog, and PostgreSQL integration tests.
- [`frontend/`](./frontend/README.md) — React + Vite + TypeScript client.

## 🗺️ Roadmap

- [x] SQLite configuration
- [x] Database models (MVP)
- [x] Initial Alembic migration
- [x] Schemas for exercises, routines, workout sessions, sets, and user profiles
- [x] Password sign-in by username or email, persistent sessions, and the current-user profile
- [x] Exercise catalog API with muscle and equipment filters
- [x] Routine API with public reads and owner-only writes
- [x] Private workout logging, active session recovery, and session history listing
- [x] PostgreSQL API integration tests
- [ ] Google OAuth authentication
- [ ] Frontend bootstrap (PWA)
- [ ] Workout history UI, personal records, and per-exercise progress
- [ ] Migrate the application database from SQLite to PostgreSQL

**Out of MVP scope (for now):** AI-generated plans, social features, and push notifications.

## 🧠 Design Decisions

- **RPE** is stored as `Numeric(3, 1)`, with one decimal place (for example, `8.5`).
- **Exercise catalog** is predefined and read-only for users: they cannot create, update, or delete catalog exercises.
- **Routines** are publicly readable; only their owners can modify or delete them.
- **Workout sessions** are private because they contain personal training data.
- **Workout duration** is `completed_at - started_at`. The server records `completed_at` when the user finishes the workout; individual sets track only whether they are completed.
- **Routine sets** can store planned reps, weight, and RPE. A routine needs at least one exercise, and every exercise needs at least one set, even if its targets are blank. Starting a routine copies them into separate workout sets so you can log what you actually did without changing the plan.

## 🤝 Contributing

This is a personal project under construction, but if you'd like to suggest improvements, please open an issue before sending a pull request.

---

<div align="center">

*Built in the gym, one set at a time.* 💪

</div>
