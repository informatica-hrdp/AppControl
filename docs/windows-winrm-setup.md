# Configuración de WinRM en Windows Server (para monitoreo sin agente)

AppControl se conecta a servidores Windows mediante **WinRM (Windows Remote Management)** usando los puertos **5985 (HTTP)** o **5986 (HTTPS)**.

> [!NOTE]
> Para el **Hito 1**, AppControl únicamente ejecuta consultas de **solo lectura** (`Get-Service`, uso de CPU/RAM/Disco). No modifica archivos ni reinicia servicios.

---

## 1. Verificar si WinRM ya está escuchando

Ejecutá esto en **PowerShell (como Administrador)** dentro del servidor Windows que querés monitorear:

```powershell
# Ver estado del servicio WinRM
Get-Service WinRM

# Ver qué listeners (5985 / 5986) están activos
winrm enumerate winrm/config/listener

# Probar conectividad desde el servidor Dokploy o tu PC Windows
Test-NetConnection -ComputerName <IP_DEL_SERVIDOR_WINDOWS> -Port 5985
```

Si `TcpTestSucceeded` da `True` en `5985` o `5986`, ya tenés el puerto abierto.

---

## 2. Habilitar WinRM rápidamente en un servidor de prueba

En PowerShell **como Administrador** en el servidor Windows destino:

```powershell
# Habilita WinRM y crea la regla de firewall para red privada/dominio
Enable-PSRemoting -Force

# Verificar perfil de red (si la interfaz figura como Public, cambiar a Domain o Private, o usar -SkipNetworkProfileCheck)
Get-NetConnectionProfile
```

### Habilitar transporte NTLM (recomendado en red interna con cuenta de dominio)
Por defecto WinRM en Windows permite autenticación Negotiate/NTLM sobre HTTP dentro de la LAN si `AllowUnencrypted` o `Negotiate` están configurados adecuadamente:

```powershell
# Confirmar métodos de autenticación habilitados en el servicio WinRM
winrm get winrm/config/service/auth
```

Para pruebas rápidas con `pywinrm` usando usuario de dominio (`DOMINIO\svc_monitor` o `svc_monitor@dominio.local`) sobre puerto `5985`:
- Con **NTLM** (`winrm_transport = ntlm`), el tráfico de autenticación va cifrado por NTLM sin requerir certificados HTTPS obligatorios en etapa de pruebas.
- Si el servidor rechaza conexiones sin cifrado de mensaje en HTTP (`5985`), en un entorno de prueba aislado podés verificar con:
  ```powershell
  winrm set winrm/config/service '@{AllowUnencrypted="true"}'
  ```
  *(Para producción definitiva, se recomienda configurar listener **HTTPS en puerto 5986** con un certificado de tu CA interna de Active Directory y dejar `AllowUnencrypted="false"`).*

---

## 3. Cómo habilitar WinRM por HTTPS (puerto 5986) en producción

Si tenés una Autoridad Certificadora (AD CS) interna o querés usar un certificado autofirmado en el servidor:

```powershell
# Ejemplo rápido con certificado autofirmado (valido 3 años) para red interna
$cert = New-SelfSignedCertificate -DnsName $env:COMPUTERNAME, "$env:COMPUTERNAME.$env:USERDNSDOMAIN" -CertStoreLocation Cert:\LocalMachine\My
New-Item -Path WSMan:\localhost\Listener -Transport HTTPS -Address * -CertificateThumbPrint $cert.Thumbprint -Force

# Abrir puerto 5986 en el Firewall de Windows solo para tu subred o IP de Dokploy
New-NetFirewallRule -DisplayName "WinRM HTTPS (AppControl)" -Direction Inbound -Protocol TCP -LocalPort 5986 -RemoteAddress <IP_SERVIDOR_DOKPLOY> -Action Allow
```

En AppControl, marcá **Usar SSL (HTTPS)**, puerto **5986**, transporte **ntlm**, y dejá desactivada la verificación estricta de certificado si es autofirmado.

---

## 4. Cuenta de servicio recomendada en Active Directory

1. Creá una cuenta estándar de dominio, por ejemplo `svc_appcontrol` (sin privilegios de Domain Admin).
2. En los servidores a monitorear, agregala al grupo local **Remote Management Users** (permite acceso WinRM sin ser Administrador local completo) y al grupo **Performance Monitor Users** (para leer contadores de CPU/RAM).
3. Verificá que la cuenta pueda listar servicios:
   ```powershell
   # Desde otra máquina del dominio, probar con credenciales de svc_appcontrol
   Invoke-Command -ComputerName <SERVIDOR> -Credential (Get-Credential) -ScriptBlock { Get-Service | Select-Object -First 5 }
   ```
4. Cargá en AppControl:
   - Usuario: `DOMINIO\svc_appcontrol` (o `svc_appcontrol@tu-dominio.local`)
   - Puerto: `5985` (o `5986` con SSL)
   - Botón **Probar conexión** y **Descubrir servicios**.

---

## 5. Caso particular: PC con Windows 11 (con servicios web o fuera de dominio)

A nivel de WinRM (`Get-Service`, CPU/RAM/Disco), **Windows 11 funciona igual que Windows Server** y se carga en AppControl con el tipo **Windows Server (WinRM)**. La diferencia es que Windows 11 trae WinRM deshabilitado de fábrica y suele bloquearlo si la red figura como **Pública** o si usás una cuenta Microsoft/PIN.

### Si solo querés monitorear las URLs/puertos web de esa Windows 11
No necesitás habilitar WinRM: cargá un nodo tipo **Sitio Web / API** (o **Red**) y agregá chequeos **HTTP** / **TCP** apuntando a `http://<IP_WIN11>:<PUERTO>`.

### Si además querés monitorear Servicios de Windows, CPU, RAM y Disco en Windows 11
En la PC con Windows 11, abrí **PowerShell como Administrador**:

```powershell
# 1. Ver el perfil de red (si NetworkCategory dice Public, pasalo a Private)
Get-NetConnectionProfile
# Ejemplo (reemplazá "Ethernet" por el InterfaceAlias que corresponda):
Set-NetConnectionProfile -InterfaceAlias "Ethernet" -NetworkCategory Private

# 2. Habilitar WinRM
Enable-PSRemoting -Force

# 3. Permitir tráfico de prueba con pywinrm en red interna sobre HTTP (5985)
winrm set winrm/config/service '@{AllowUnencrypted="true"}'

# 4. Habilitar puerto 5985 en el Firewall para red interna
New-NetFirewallRule -DisplayName "WinRM HTTP 5985 (AppControl)" -Direction Inbound -Protocol TCP -LocalPort 5985 -Action Allow
```

> [!TIP]
> **Cuentas en Windows 11:** Si iniciás sesión en esa Windows 11 con una **cuenta Microsoft o PIN**, WinRM suele rechazar la autenticación. Usá una **cuenta de dominio** (`DOMINIO\svc_appcontrol`) si está en el AD, o creá un **usuario local dedicado** (ej. `svc_monitor`) y agregalo al grupo `Remote Management Users` y `Performance Monitor Users`.


---

## 6. Prueba local desde Docker Desktop (contenedor backend -> Windows anfitrión)

Si querés validar los probes de Windows (`windows_service` y `windows_system`) sin un servidor aparte, podés usar tu propia PC Windows como destino desde el backend en Docker:

1. En **PowerShell como Administrador** en tu PC:
   ```powershell
   Enable-PSRemoting -Force -SkipNetworkProfileCheck
   winrm set winrm/config/service '@{AllowUnencrypted="true"}'
   New-NetFirewallRule -DisplayName "WinRM HTTP 5985 (Docker dev)" -Direction Inbound -Protocol TCP -LocalPort 5985 -Action Allow
   ```
2. Creá un usuario local dedicado (evitá cuentas Microsoft/PIN):
   ```powershell
   $pw = Read-Host -AsSecureString "Password para svc_monitor"
   New-LocalUser -Name "svc_monitor" -Password $pw -PasswordNeverExpires
   Add-LocalGroupMember -Group "Remote Management Users" -Member "svc_monitor"
   Add-LocalGroupMember -Group "Performance Monitor Users" -Member "svc_monitor"
   ```
3. En el backend corriendo en Docker Desktop, el anfitrión se alcanza como `host.docker.internal` (verificado en este entorno). Cargá en AppControl un nodo **Windows Server (WinRM)**:
   - Dirección: `host.docker.internal`
   - Puerto: `5985`
   - Usuario: `%COMPUTERNAME%\svc_monitor`
   - Contraseña: la que definiste
   - SSL: desactivado
4. Usá **Probar conexión** y **Descubrir servicios**. Al terminar las pruebas, podés apagar WinRM con `Stop-Service WinRM` y eliminar la regla de firewall.
