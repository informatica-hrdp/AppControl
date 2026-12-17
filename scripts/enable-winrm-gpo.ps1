<#
.SYNOPSIS
    Habilita WinRM de forma idempotente para el monitoreo remoto con AppControl.

.DESCRIPTION
    Pensado para desplegarse como script de inicio via GPO (se ejecuta como SYSTEM)
    o manualmente en una consola PowerShell elevada. Configura el servicio WinRM,
    el listener HTTP 5985, reglas de firewall y opcionalmente el listener HTTPS 5986.
    Tambien puede agregar la cuenta de servicio a los grupos locales requeridos.

.PARAMETER AllowedSourceIp
    IP, subred o lista separada por comas del/los servidores Dokploy que pueden
    conectarse (ej: "10.0.0.50" o "10.0.0.0/24"). Si se omite, el acceso queda
    permitido desde cualquier origen (menos seguro; usar en produccion).

.PARAMETER ServiceAccount
    Cuenta de dominio o local que usara AppControl (ej: "EMPRESA\svc_appcontrol").
    Si se indica, se agrega a Remote Management Users (SID S-1-5-32-580) y
    Performance Monitor Users (SID S-1-5-32-558).

.PARAMETER Https
    Ademas del listener HTTP, crea el listener HTTPS en el puerto 5986.

.PARAMETER HttpsThumbprint
    Huella del certificado a usar para HTTPS (requerida si se pasa -Https).
    El certificado debe estar en Cert:\LocalMachine\My.

.PARAMETER AllowUnencrypted
    Permite trafico HTTP sin cifrado de mensaje en WinRM. Solo para pruebas;
    con transporte NTLM pywinrm normalmente no lo necesita.

.EXAMPLE
    .\enable-winrm-gpo.ps1 -AllowedSourceIp "10.0.0.50" -ServiceAccount "EMPRESA\svc_appcontrol"

.EXAMPLE
    .\enable-winrm-gpo.ps1 -AllowedSourceIp "10.0.0.50" -Https -HttpsThumbprint "ABCDEF0123456789"
#>
[CmdletBinding()]
param(
    [string]$AllowedSourceIp = "",
    [string]$ServiceAccount = "",
    [switch]$Https,
    [string]$HttpsThumbprint = "",
    [switch]$AllowUnencrypted
)

$ErrorActionPreference = "Stop"

function Write-Log {
    param([string]$Message)
    Write-Output ("[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message)
}

# 1) Servicio WinRM con inicio automatico
Set-Service -Name WinRM -StartupType Automatic
if ((Get-Service WinRM).Status -ne "Running") {
    Start-Service WinRM
}
Write-Log "Servicio WinRM en ejecucion (inicio automatico)."

# 2) Configuracion base y listener HTTP 5985
Enable-PSRemoting -SkipNetworkProfileCheck -Force | Out-Null
Write-Log "Enable-PSRemoting aplicado."

if ($AllowUnencrypted) {
    winrm set winrm/config/service '@{AllowUnencrypted="true"}' | Out-Null
    Write-Log "AllowUnencrypted habilitado en WinRM (solo recomendado para pruebas)."
}

# 3) Firewall HTTP: regla propia restringida al origen
$httpRuleName = "AppControl WinRM HTTP (5985)"
Get-NetFirewallRule -DisplayName $httpRuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule

$fwParams = @{
    DisplayName = $httpRuleName
    Direction   = "Inbound"
    Protocol    = "TCP"
    LocalPort   = 5985
    Action      = "Allow"
    Profile     = "Domain,Private"
    Enabled     = "True"
}

if ($AllowedSourceIp -ne "") {
    $fwParams["RemoteAddress"] = $AllowedSourceIp
    # Deshabilitar las reglas amplias que crea Enable-PSRemoting para 5985
    Get-NetFirewallRule -Direction Inbound -Enabled True -ErrorAction SilentlyContinue | ForEach-Object {
        $rule = $_
        $ports = @(($rule | Get-NetFirewallPortFilter -ErrorAction SilentlyContinue).LocalPort)
        if (($ports -contains "5985") -and ($rule.DisplayName -ne $httpRuleName)) {
            Disable-NetFirewallRule -Name $rule.Name -ErrorAction SilentlyContinue
        }
    }
}
New-NetFirewallRule @fwParams | Out-Null

if ($AllowedSourceIp -ne "") {
    Write-Log "Regla de firewall TCP 5985 creada solo para: $AllowedSourceIp"
} else {
    Write-Log "Regla de firewall TCP 5985 creada para cualquier origen (usar -AllowedSourceIp en produccion)."
}

# 4) HTTPS opcional (5986)
if ($Https) {
    if ([string]::IsNullOrWhiteSpace($HttpsThumbprint)) {
        throw "Con -Https tenes que indicar -HttpsThumbprint (huella del certificado en Cert:\LocalMachine\My)."
    }

    $httpsListener = Get-ChildItem WSMan:\localhost\Listener -ErrorAction SilentlyContinue |
        Where-Object { $_.Keys -contains "Transport=HTTPS" }
    if (-not $httpsListener) {
        New-Item -Path WSMan:\localhost\Listener -Transport HTTPS -Address * -CertificateThumbPrint $HttpsThumbprint -Force | Out-Null
        Write-Log "Listener HTTPS creado en puerto 5986."
    } else {
        Write-Log "Ya existia un listener HTTPS; no se modifico."
    }

    $httpsRuleName = "AppControl WinRM HTTPS (5986)"
    Get-NetFirewallRule -DisplayName $httpsRuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    $httpsFw = @{
        DisplayName = $httpsRuleName
        Direction   = "Inbound"
        Protocol    = "TCP"
        LocalPort   = 5986
        Action      = "Allow"
        Profile     = "Domain,Private"
        Enabled     = "True"
    }
    if ($AllowedSourceIp -ne "") {
        $httpsFw["RemoteAddress"] = $AllowedSourceIp
    }
    New-NetFirewallRule @httpsFw | Out-Null
    Write-Log "Regla de firewall TCP 5986 creada."
}

# 5) Cuenta de servicio en grupos locales (por SID, independiente del idioma)
if ($ServiceAccount -ne "") {
    $groups = @(
        @{ Sid = "S-1-5-32-580"; Name = "Remote Management Users" },
        @{ Sid = "S-1-5-32-558"; Name = "Performance Monitor Users" }
    )
    foreach ($g in $groups) {
        try {
            $localGroup = Get-LocalGroup -SID $g.Sid -ErrorAction Stop
            $members = @(Get-LocalGroupMember -SID $g.Sid -ErrorAction Stop | Select-Object -ExpandProperty Name)
            $already = $members | Where-Object { $_ -ieq $ServiceAccount }
            if ($already) {
                Write-Log "La cuenta $ServiceAccount ya era miembro de '$($g.Name)'."
            } else {
                Add-LocalGroupMember -Group $localGroup -Member $ServiceAccount -ErrorAction Stop
                Write-Log "Cuenta $ServiceAccount agregada al grupo '$($g.Name)'."
            }
        } catch {
            Write-Warning "No se pudo agregar $ServiceAccount al grupo '$($g.Name)': $($_.Exception.Message)"
        }
    }
}

# 6) Resumen
Write-Log "Listeners configurados:"
winrm enumerate winrm/config/listener
