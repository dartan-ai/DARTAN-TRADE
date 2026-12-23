# Arranca o para DARTAN TRADE en Windows sin Docker, con SQLite y caché en memoria.
# Con -Movil también se puede abrir desde los dispositivos de la misma red wifi.
param([ValidateSet("iniciar", "parar")][string]$Accion = "iniciar", [switch]$SinNavegador, [switch]$Movil)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Raiz = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Raiz "backend"
$Frontend = Join-Path $Raiz "frontend"
$Estado = Join-Path $Raiz ".local"
$Procesos = Join-Path $Estado "procesos.json"
$PuertoWeb = 55055
$PuertoApi = 55056
$Url = "http://localhost:$PuertoWeb"
$Regla = "DARTAN TRADE movil"

function Invoke-Paso([string]$Texto, [scriptblock]$Orden) {
    Write-Host $Texto
    & $Orden | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Ha fallado: $Texto" }
}

# Repite un paso solo si ha cambiado lo que lo determina.
function Invoke-SiCambia([string]$Nombre, [string]$Valor, [scriptblock]$Paso) {
    $marca = Join-Path $Estado "$Nombre.txt"
    if ((Test-Path $marca) -and ((Get-Content $marca -Raw).Trim() -eq $Valor)) { return }
    & $Paso
    Set-Content $marca $Valor
}

function Stop-Dartan {
    if (-not (Test-Path $Procesos)) { return }
    foreach ($p in @(Get-Content $Procesos -Raw | ConvertFrom-Json | ForEach-Object { $_ })) {
        $vivo = Get-Process -Id $p.id -ErrorAction SilentlyContinue
        # Windows reutiliza los identificadores: la hora de inicio confirma que es el nuestro.
        if ($vivo -and $vivo.StartTime.Ticks.ToString() -eq $p.inicio) {
            taskkill.exe /PID $p.id /T /F | Out-Null
        }
    }
    Remove-Item $Procesos
}

function Start-Servicio([string]$Nombre, [string]$Programa, [string[]]$Argumentos, [string]$Carpeta) {
    $p = Start-Process $Programa -ArgumentList $Argumentos -WorkingDirectory $Carpeta -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $Estado "$Nombre.log") -RedirectStandardError (Join-Path $Estado "$Nombre-errores.log")
    [pscustomobject]@{ nombre = $Nombre; id = $p.Id; inicio = $p.StartTime.Ticks.ToString() }
}

function Wait-Respuesta([string]$Direccion) {
    for ($i = 0; $i -lt 60; $i++) {
        try {
            Invoke-WebRequest $Direccion -UseBasicParsing -TimeoutSec 3 | Out-Null
            return
        } catch { Start-Sleep -Seconds 1 }
    }
    throw "$Direccion no responde. Revisa los registros en $Estado"
}

function Get-Python {
    foreach ($c in @(@("py", "-3"), @("python"))) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $extra = @($c | Select-Object -Skip 1)
        & $c[0] @extra -c "import sys; sys.exit(sys.version_info < (3, 12))"
        if ($LASTEXITCODE -eq 0) { return , $c }
    }
    throw "Hace falta Python 3.12 o posterior: https://www.python.org/downloads/"
}

function Get-RedLocal {
    # Get-NetIPConfiguration falla en algunos PC cuando Windows repite un adaptador.
    $red = Get-NetRoute -DestinationPrefix "0.0.0.0/0" -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { (Get-NetAdapter -InterfaceIndex $_.InterfaceIndex -ErrorAction SilentlyContinue).Status -contains "Up" } |
        Sort-Object { $_.RouteMetric + $_.InterfaceMetric } | Select-Object -First 1
    if (-not $red) { throw "Este PC no está conectado a ninguna red. Conéctalo a la misma wifi que el móvil." }
    if ((Get-NetConnectionProfile -InterfaceIndex $red.InterfaceIndex).NetworkCategory -eq "Public") {
        throw "Windows trata esta red como pública y no deja entrar al móvil. Si es la red de tu casa, abre Configuración > Red e Internet > Propiedades de la conexión, marca 'Red privada' y vuelve a abrir movil.cmd. No lo hagas en una wifi de un bar, un hotel o el trabajo."
    }
    @(Get-NetIPAddress -InterfaceIndex $red.InterfaceIndex -AddressFamily IPv4)[0].IPAddress
}

# Solo permite este puerto, en redes privadas y a dispositivos de la misma red.
function Enable-AccesoMovil {
    if (Get-NetFirewallRule -DisplayName $Regla -ErrorAction SilentlyContinue) { return }
    Write-Host "Windows va a pedir permiso para que el móvil pueda conectarse. Pulsa Sí."
    $orden = "New-NetFirewallRule -DisplayName '$Regla' -Direction Inbound -Action Allow -Protocol TCP -LocalPort $PuertoWeb -Profile Private,Domain -RemoteAddress LocalSubnet"
    try { Start-Process powershell.exe -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList "-NoProfile", "-Command", $orden } catch { }
    if (-not (Get-NetFirewallRule -DisplayName $Regla -ErrorAction SilentlyContinue)) { throw "Sin ese permiso el móvil no puede conectarse. Vuelve a abrir movil.cmd y pulsa Sí." }
}

try {
    New-Item -ItemType Directory -Force $Estado | Out-Null
    Stop-Dartan
    if ($Accion -eq "parar") { Write-Host "DARTAN TRADE está parado."; exit 0 }

    if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw "Hace falta Node.js 22 o posterior: https://nodejs.org" }
    foreach ($puerto in $PuertoWeb, $PuertoApi) {
        if (Get-NetTCPConnection -LocalPort $puerto -State Listen -ErrorAction SilentlyContinue) {
            throw "Otro programa ya usa el puerto $puerto."
        }
    }

    $escucha = "127.0.0.1"
    if ($Movil) {
        $urlMovil = "http://$(Get-RedLocal):$PuertoWeb"
        Enable-AccesoMovil
        $escucha = "0.0.0.0"
        $env:DARTAN_ALLOWED_ORIGINS = "$Url,http://127.0.0.1:$PuertoWeb,$urlMovil"
        $env:DARTAN_MOBILE_URL = $urlMovil
    }

    $env:PYTHONUTF8 = "1"
    $env:BACKEND_URL = "http://127.0.0.1:$PuertoApi"
    $python = Join-Path $Backend ".venv\Scripts\python.exe"

    Set-Location $Backend
    if (-not (Test-Path $python)) {
        $base = Get-Python
        $extra = @($base | Select-Object -Skip 1)
        Invoke-Paso "Creando el entorno de Python..." { & $base[0] @extra -m venv .venv }
    }
    Invoke-SiCambia "python" (Get-FileHash requirements.lock).Hash {
        Invoke-Paso "Instalando las dependencias del servidor..." { & $python -m pip install --disable-pip-version-check -q -r requirements.lock }
    }
    Invoke-Paso "Preparando la base de datos..." { & $python -m alembic upgrade head }

    Set-Location $Frontend
    Invoke-SiCambia "node" (Get-FileHash package-lock.json).Hash {
        Invoke-Paso "Instalando las dependencias de la interfaz..." { npm.cmd ci --no-fund --no-audit }
    }
    $fuentes = Get-ChildItem src, package-lock.json, next.config.ts -Recurse -File | Get-FileHash | ForEach-Object { $_.Hash }
    Invoke-SiCambia "interfaz" ($fuentes -join ",") {
        Invoke-Paso "Compilando la interfaz..." { npm.cmd run build }
    }

    Write-Host "Arrancando..."
    $lista = @(Start-Servicio "api" $python @("-m", "uvicorn", "app.main:create_app", "--factory", "--host", "127.0.0.1", "--port", $PuertoApi) $Backend)
    ConvertTo-Json $lista | Set-Content $Procesos
    if ($Movil) {
        # Sin cuenta, cualquiera de la red podría crearla: se comprueba antes de abrir la web.
        Wait-Respuesta "http://127.0.0.1:$PuertoApi/api/health"
        if ((Invoke-RestMethod "http://127.0.0.1:$PuertoApi/api/auth/state").setup_required) {
            Stop-Dartan
            throw "Abre primero iniciar.cmd y crea tu cuenta. Después abre movil.cmd."
        }
    }
    $lista += Start-Servicio "web" (Get-Command node).Source @("node_modules/next/dist/bin/next", "start", "-H", $escucha, "-p", $PuertoWeb) $Frontend
    ConvertTo-Json $lista | Set-Content $Procesos

    Wait-Respuesta "http://127.0.0.1:$PuertoWeb/api/health"
    Write-Host "DARTAN TRADE está en marcha en $Url"
    if ($Movil) {
        Write-Host ""
        Write-Host "En el móvil, conectado a la misma wifi, escribe esta dirección:" -ForegroundColor Green
        Write-Host "    $urlMovil" -ForegroundColor Green
        Write-Host "También la tienes en Ajustes. Esta ventana se puede cerrar."
    }
    if (-not $SinNavegador) { Start-Process $Url }
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
