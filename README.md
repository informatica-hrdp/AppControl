# AppControl — Monitor de Infraestructura y Servicios IT

Plataforma liviana y modular (*agentless*) para controlar servicios web, redes, contenedores Docker, servidores Linux y servidores Windows desde Dokploy o Docker local.

## Alcance actual (Hito 0 + Hito 1)
- **Autenticación con roles:** `admin`, `operator` y `viewer` con JWT.
- **Sin agentes en servidores:**
  - **Web / APIs:** HTTP/HTTPS, tiempo de respuesta, palabra clave en respuesta, vencimiento de certificado SSL y opción de ignorar SSL autofirmado interno.
  - **Redes:** Ping ICMP, apertura de puertos TCP y resolución DNS interna.
  - **Docker:** Contenedores en el mismo host Dokploy (vía `docker-socket-proxy` solo lectura) y en otros servidores Linux (vía SSH).
  - **Linux:** SSH (CPU, RAM, disco, servicios `systemd`) con autodescubrimiento de unidades.
  - **Windows Server:** WinRM (CPU, RAM, disco, Servicios de Windows) con autodescubrimiento de servicios.
- **Anti-ruido:** Reintentos configurables antes de declarar caída, cooldown de alertas y supresión automática cuando cae el nodo padre.
- **Notificaciones:** Bot de **Telegram** y **Email vía Gmail SMTP**, configurables y testeables desde el panel web.

## Inicio rápido en Docker Desktop local

1. Copiá el archivo de ejemplo de variables:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Editá `.env` (cambiá `APP_SECRET_KEY` y `ADMIN_PASSWORD`).
3. Levantá el entorno de desarrollo con objetivos de prueba (`dummy-web` y `dummy-linux`):
   ```powershell
   docker compose -f docker-compose.dev.yml up --build -d
   ```
4. Abrí el panel en `http://localhost:3000` e ingresá con tu usuario `admin`.

### Objetivos simulados incluidos en `docker-compose.dev.yml`
- **Web de prueba (`dummy-web`):** `http://dummy-web:8080/health` (desde Docker) o `http://localhost:8081/health`.
  - Podés forzar fallas con `POST http://localhost:8081/toggle-fail` o deteniendo el contenedor: `docker compose -f docker-compose.dev.yml stop dummy-web`.
- **Linux SSH de prueba (`dummy-linux`):** Host `dummy-linux`, puerto `22` (desde Docker), usuario `monitor`, contraseña `monitorpass`. Incluye `python3` y un emulador de `systemctl` (estado en `/etc/dummy-units`) para probar `linux_service` y el autodescubrimiento sin systemd real.
  - Unidades iniciales: `sshd.service` y `dummy-web.service` activas, `cron.service` inactiva.
  - Para simular caída/recuperación de un servicio: `docker exec appcontrol-dummy-linux-1 sed -i 's/^sshd.service|active/sshd.service|inactive/' /etc/dummy-units` (y viceversa para recuperarlo).

## Documentación adicional
- [Guía de configuración WinRM en Windows Server](docs/windows-winrm-setup.md)
- [Guía de despliegue en Dokploy (GitHub o SSH interno)](docs/dokploy-deployment.md)
