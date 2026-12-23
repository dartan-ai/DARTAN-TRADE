# Arranca o para DARTAN TRADE en Windows sin Docker, con SQLite y caché en memoria.
param([ValidateSet("iniciar", "parar")][string]$Accion = "iniciar", [switch]$SinNavegador)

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
    $lista += Start-Servicio "web" (Get-Command node).Source @("node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1", "-p", $PuertoWeb) $Frontend
    ConvertTo-Json $lista | Set-Content $Procesos

    Wait-Respuesta "http://127.0.0.1:$PuertoWeb/api/health"
    Write-Host "DARTAN TRADE está en marcha en $Url"
    if (-not $SinNavegador) { Start-Process $Url }
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
