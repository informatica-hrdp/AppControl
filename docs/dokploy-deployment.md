# Despliegue en Dokploy (Red Interna)

Podés desplegar AppControl en Dokploy de dos formas: **conectando un repositorio Git (GitHub/Gitea)** o **copiando la carpeta por SSH en tu red interna**.

---

## Preparación previa (común a ambos métodos)

1. **Generar clave maestra (`APP_SECRET_KEY`):**
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
2. **Bot de Telegram:**
   - Hablá con `@BotFather` en Telegram, ejecutá `/newbot` y guardá el `TELEGRAM_BOT_TOKEN`.
   - Enviá un mensaje a tu bot y consultá `https://api.telegram.org/bot<TOKEN>/getUpdates` (o usá `@userinfobot`) para obtener tu `TELEGRAM_CHAT_ID` (o el ID negativo de tu grupo de IT).
3. **Contraseña de aplicación de Gmail:**
   - En tu cuenta de Google → *Seguridad* → activar *Verificación en 2 pasos* → *Contraseñas de aplicaciones* → generar una clave de 16 caracteres para `GMAIL_APP_PASSWORD`.

---

## Opción A: Despliegue en Dokploy vía Git (GitHub / GitLab / Gitea interno)

1. Subí este proyecto a tu repositorio Git (asegurate de **NO subir** `.env`).
2. En el panel de **Dokploy**:
   - Creá un nuevo proyecto → **Create Service → Compose**.
   - Seleccioná **Git Provider** (GitHub o Git personalizado) y elegí tu repositorio y rama (`main`).
   - En **Compose Path**, dejá `./docker-compose.yml`.
3. En la pestaña **Environment** del servicio en Dokploy, pegá tus variables de producción:
   ```env
   APP_SECRET_KEY=tu-clave-generada
   ADMIN_USERNAME=admin
   ADMIN_PASSWORD=una-password-segura
   POSTGRES_PASSWORD=otra-password-segura
   FRONTEND_PORT=3000
   RESULTS_RETENTION_DAYS=30
   ```
   *(Importante: una vez desplegado, **no cambies `APP_SECRET_KEY`**, ya que con esa clave se cifran las credenciales de servidores, Telegram y Gmail en la base de datos. El backend queda accesible solo dentro de la red Docker en el puerto interno `8000` para evitar conflictos con otros servicios de Dokploy).*
4. Hacé clic en **Deploy**.
5. Verificá que el contenedor `backend` tenga acceso a tu LAN interna y al proxy `docker-socket-proxy`.

---

## Opción B: Copia directa por SSH en red interna (sin GitHub)

Si preferís no subir el código a GitHub y copiarlo directo al servidor Dokploy dentro de tu red interna:

1. Desde tu PC Windows (PowerShell), copiá el proyecto al servidor Linux de Dokploy (excluyendo `.env`, `node_modules` y `.next`):
   ```powershell
   # Ejemplo usando scp o tar+ssh hacia /opt/appcontrol en el servidor Dokploy
   tar --exclude='.git' --exclude='node_modules' --exclude='frontend/.next' --exclude='.env' -czf appcontrol.tar.gz .
   scp appcontrol.tar.gz usuario@IP_DOKPLOY:/tmp/
   ```
2. En el servidor Dokploy por SSH:
   ```bash
   sudo mkdir -p /opt/appcontrol
   sudo tar -xzf /tmp/appcontrol.tar.gz -C /opt/appcontrol
   cd /opt/appcontrol
   cp .env.example .env
   nano .env   # completar APP_SECRET_KEY, ADMIN_PASSWORD y POSTGRES_PASSWORD
   ```
3. En **Dokploy**:
   - Creá un servicio tipo **Compose** con origen **Raw** (pegar el contenido de `docker-compose.yml` apuntando a `/opt/appcontrol/backend` y `/opt/appcontrol/frontend`) **o** levantalo directamente en el servidor con `docker compose up -d --build` si querés gestionarlo por CLI.
   - Si usás **Raw Compose** en Dokploy, reemplazá los `context: ./backend` y `context: ./frontend` por rutas absolutas `/opt/appcontrol/backend` y `/opt/appcontrol/frontend`.

---

## Acceso desde tu red interna

- Dashboard Web: `http://<IP_SERVIDOR_DOKPLOY>:3000` (o detrás de un dominio interno en Traefik de Dokploy, ej. `http://monitor.empresa.local`).
- El frontend redirige internamente `/api-proxy/*` hacia `http://backend:8000` dentro de la red de Docker, por lo que funciona desde cualquier PC de la red sin problemas de CORS ni de `localhost`.
