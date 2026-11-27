# GoldPAS RWA Backend

Backend API for **GoldPAS** (Gold-Backed Real-World Asset Tokenization & Shariah-Compliant Custody/Succession Platform), built with **FastAPI**, **PostgreSQL 18**, and **Hyperledger Besu / EVM** integration.

## Tech Stack

- **API Framework:** FastAPI + Uvicorn (`backend/main.py`, `backend/app.py`)
- **Database & Migrations:** PostgreSQL 18, SQLAlchemy (async + sync), Alembic (`backend/alembic.ini`)
- **Blockchain / EVM:** Web3.py targeting Hyperledger Besu / EVM (`RPC_URL=http://127.0.0.1:8545`, with `CHAIN_MOCK_FALLBACK=true` supported for local development)
- **Auth & RBAC:** JWT (`HS256`) with 5 roles (`VAULT_MAKER`, `COMPLIANCE_CHECKER`, `TREASURY_ADMIN`, `SHARIAH_OFFICER`, `INVESTOR`)

## Local Setup

1. **Install dependencies:**
   ```bash
   pip install -r backend/requirements.txt
   ```

2. **Configure environment:**
   Copy `backend/.env.example` to `backend/.env` and update values if needed (default local Postgres: `goldpas` / `goldpas_secret` / `goldpas_rwa`).

3. **Start PostgreSQL (and optionally Besu via Docker):**
   ```bash
   docker compose -f docker-compose.besu.yml up -d
   ```
   *(If running PostgreSQL 18 locally without Docker, ensure `CHAIN_MOCK_FALLBACK=true` is set in `backend/.env` and database `goldpas_rwa` exists for user `goldpas`.)*

4. **Run Alembic migrations:**
   ```bash
   alembic -c backend\alembic.ini upgrade head
   ```

5. **Run seed scripts:**
   ```bash
   python -m backend.seeds.seed_roles_and_users
   python -m backend.seeds.seed_lookup_master
   python -m backend.seeds.seed_demo_gold_bars
   ```

6. **Start the server:**
   ```bash
   python -m backend.main
   ```

## API Docs & Verification

- **Health Check:** `GET http://localhost:8000/health`
- **Swagger UI:** `http://localhost:8000/docs`
- **Login Endpoint:** `POST http://localhost:8000/api/iam/login`

### Demo Credentials (password: `password123`)

| Role | Email |
| --- | --- |
| `VAULT_MAKER` | `maker@goldpas.pk` |
| `COMPLIANCE_CHECKER` | `checker@goldpas.pk` |
| `TREASURY_ADMIN` | `treasury@goldpas.pk` |
| `SHARIAH_OFFICER` | `shariah@goldpas.pk` |
| `INVESTOR` | `investor1@goldpas.pk` |
| `INVESTOR` | `investor2@goldpas.pk` |

Example login request:
```bash
curl -X POST http://localhost:8000/api/iam/login \
  -H "Content-Type: application/json" \
  -d '{"email": "maker@goldpas.pk", "password": "password123"}'
```

## Running Tests

```bash
python -m pytest -v
```
