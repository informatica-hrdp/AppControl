# MEMORY — AppControl

Notas de contexto del proyecto para futuras sesiones. **No guardar secretos reales en este archivo.**

## Qué es
Monitor de infraestructura y servicios IT, agentless, para Dokploy/Docker local. Alcance implementado: **Hito 0 + Hito 1**.

- **Backend:** FastAPI + SQLAlchemy async + scheduler propio (`backend/app/`).
- **Frontend:** Next.js 15 (standalone) + Tailwind (`frontend/src/`).
- **DB:** PostgreSQL 16 (producción/Dokploy) o SQLite (tests).
- **Chequeos:** `http`, `tcp`, `ping`, `dns`, `docker_container`, `linux_service`, `linux_system`, `windows_service`, `windows_system`.
- **Roles:** `admin`, `operator`, `viewer` (JWT). Secretos cifrados con Fernet derivado de `APP_SECRET_KEY`.
- **Notificaciones:** Telegram y Gmail SMTP, configurables desde el panel.
- **Anti-ruido:** `failure_threshold`, cooldown, supresión por nodo padre.

## Estado del repositorio
- Remoto: `https://github.com/informatica-hrdp/AppControl.git`
- Rama: `main` (trackea `origin/main`).
- Identidad local configurada: `informatica-hrdp <informatica.hrdp@gmail.com>`.
- Git Credential Manager configurado y verificado con la cuenta `informatica-hrdp`.
- Commits publicados:
  - `ba1e507` — primer commit (autor reescrito a informatica-hrdp).
  - `fe6f24a` — fix: endurecer despliegue en Dokploy y arranque del backend:
    - `docker-compose.yml`: `APP_SECRET_KEY` y `POSTGRES_PASSWORD` obligatorias (`${VAR:?...}`).
    - `backend/app/main.py`: `init_database()` con retry/backoff si Postgres aún no acepta conexiones.
    - `backend/.dockerignore` y `frontend/.dockerignore`.
- `.env` NO está rastreado (solo `.env.example`). `backend/test_appcontrol.db` y `.kilo/` están ignorados.
- Worktrees viejos de Kilo en `.kilo/worktrees/` (4, limpios, mismo commit) — pendientes de limpieza opcional.

## Entorno local de desarrollo
- `docker compose -f docker-compose.dev.yml up --build -d` levanta: postgres (healthy), docker-socket-proxy, backend (`localhost:8001`), frontend (`localhost:3000`), dummy-web (`localhost:8081`), dummy-linux (SSH `localhost:2222`, usuario `monitor` / `monitorpass`).
- Tests: 4/4 pasan ejecutando dentro del contenedor backend (`docker exec appcontrol-backend-1 python -m pytest tests -q`). Nota: `pytest.ini` no se aplica en el contenedor (solo se monta `backend/tests`), de ahí el warning de `pytest-asyncio`.
- Datos locales de prueba en Postgres: 3 hosts, 2 checks (uno pausado), alertas por email reales verificadas.

## Despliegue en Dokploy (pendiente de ejecución)
Pasos acordados:
1. Conectar GitHub en Dokploy: cuenta `informatica-hrdp` vía GitHub App sobre el repo (o Deploy Key de solo lectura).
2. **Create Service → Compose**: repo `informatica-hrdp/AppControl`, rama `main`, Compose Path `./docker-compose.yml`.
3. Variables de entorno en Dokploy:
   - `APP_SECRET_KEY` (obligatoria, **no cambiar después del primer deploy**: cifra credenciales).
   - `ADMIN_USERNAME`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`.
   - `POSTGRES_DB=appcontrol`, `POSTGRES_USER=appcontrol`, `POSTGRES_PASSWORD` (obligatoria).
   - `FRONTEND_PORT=3010` (Dokploy suele usar el 3000 para su panel).
   - `RESULTS_RETENTION_DAYS=30`, `CORS_ORIGINS=*`, `NEXT_PUBLIC_API_URL=/api-proxy`.
   - Opcionales: `TELEGRAM_*`, `EMAIL_*`, `GMAIL_*` (también editables desde el panel).
4. Deploy y verificar logs/healthchecks; acceder a `http://<IP_DOKPLOY>:3010/login` y cambiar la contraseña del admin.
5. Configurar notificaciones y probarlas; cargar nodos/chequeos reales.
6. Recomendado: backups del volumen `appcontrol_pgdata` y dominio interno con Traefik.

Las contraseñas y `APP_SECRET_KEY` de producción fueron generadas y entregadas al usuario; **no están guardadas en este repo** (deben estar en Dokploy/password manager).

## Deuda técnica / hallazgos pendientes
- Sin migraciones (solo `create_all`); falta Alembic.
- Estado de host puede quedar obsoleto si su chequeo primario está pausado/eliminado (`PC-ADRIAN` pausado pero host `up`; `SRV-WEB` sin chequeo).
- `POST /api/checks/{id}/run` ejecuta chequeos deshabilitados y les cambia el estado `paused`.
- Sin `package-lock.json` (builds no reproducibles, `npm install`) ni config ESLint (`npm run lint` roto).
- Sin CI ni tests de probes/notificadores/frontend.
- Retención solo de `check_results`; `incidents` y `alert_logs` crecen sin purga.
- Scheduler in-process: más de una réplica backend duplicaría chequeos/alertas.
- Chequeo que arranca `degraded` (sin pasar por `up`) no genera incidente/alerta.
- `CORS_ORIGINS=*` con `allow_credentials=True` y token en `localStorage` (aceptable en red interna; endurecer/documentar).
- `docs/dokploy-deployment.md` y `.env.example` desactualizados respecto a variables obligatorias y `FRONTEND_PORT`.

## Comandos útiles
```powershell
# Dev local
docker compose -f docker-compose.dev.yml up --build -d

# Tests en contenedor
docker exec appcontrol-backend-1 python -m pytest tests -q

# Producción compose (requiere APP_SECRET_KEY y POSTGRES_PASSWORD en entorno/.env)
docker compose -f docker-compose.yml config --quiet

# Git
git status -sb
git log --oneline -5
git ls-remote origin
```
