# Arranca o para DARTAN TRADE en Windows sin Docker, con SQLite y caché en memoria.
# Con -Movil también se puede abrir desde los dispositivos de la misma red wifi.
# restaurar: vuelve a una copia de seguridad. actualizar: descarga la última versión y arranca como la vez anterior.
# autoarranque: enciende o apaga el arranque al entrar en Windows.
param(
    [ValidateSet("iniciar", "parar", "restaurar", "actualizar", "autoarranque")][string]$Accion = "iniciar",
    [switch]$SinNavegador, [switch]$Movil, [switch]$ComoAntes, [string]$Copia
)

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
$Modo = Join-Path $Estado "modo.txt"
$Copias = Join-Path $Backend "backups"
$Acceso = Join-Path ([Environment]::GetFolderPath("Startup")) "DARTAN TRADE.lnk"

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

# Sustituye la base de datos por una copia. La actual no se borra: queda al lado con otro nombre.
function Restore-Copia {
    $lista = @(Get-ChildItem $Copias -Filter "dartan-*.db" -ErrorAction SilentlyContinue | Sort-Object Name -Descending)
    if (-not $lista) { throw "No hay copias de seguridad en $Copias" }
    $elegida = $null
    if ($Copia) {
        $elegida = $lista | Where-Object { $_.Name -eq $Copia }
    } else {
        Write-Host "Copias guardadas, de la más nueva a la más antigua:"
        for ($i = 0; $i -lt $lista.Count; $i++) {
            $fecha = [datetime]::ParseExact($lista[$i].BaseName.Substring(7), "yyyyMMdd-HHmmss", [cultureinfo]::InvariantCulture, "AssumeUniversal")
            Write-Host ("  {0}. {1:dd/MM/yyyy HH:mm}" -f ($i + 1), $fecha)
        }
        Write-Host "Lo que hayas hecho después de esa copia dejará de verse en la aplicación."
        $n = 0
        if ([int]::TryParse((Read-Host "Escribe el número de la copia, o pulsa Intro para salir"), [ref]$n) -and $n -ge 1 -and $n -le $lista.Count) { $elegida = $lista[$n - 1] }
    }
    if (-not $elegida) { Write-Host "No se ha cambiado nada."; return $false }
    Stop-Dartan
    $base = Join-Path $Backend "dartan.db"
    $antes = "dartan.db.antes-" + (Get-Date -Format "yyyyMMdd-HHmmss")
    foreach ($fin in "", "-wal", "-shm") {
        if (Test-Path "$base$fin") { Rename-Item "$base$fin" "$antes$fin" }
    }
    Copy-Item $elegida.FullName $base
    Write-Host "Copia restaurada. La base de datos anterior queda en backend\$antes"
    return $true
}

function Switch-Autoarranque {
    if (Test-Path $Acceso) {
        Remove-Item $Acceso
        Write-Host "DARTAN TRADE ya no arranca solo con Windows."
        return
    }
    $enlace = (New-Object -ComObject WScript.Shell).CreateShortcut($Acceso)
    $enlace.TargetPath = "powershell.exe"
    $enlace.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Raiz\scripts\windows.ps1`" iniciar -SinNavegador -ComoAntes"
    $enlace.WorkingDirectory = $Raiz
    $enlace.WindowStyle = 7
    $enlace.Save()
    Write-Host "DARTAN TRADE arrancará solo cada vez que entres en Windows, igual que la última vez (con móvil o sin él)."
    Write-Host "Si el PC se suspende o se apaga, el bot y los avisos se paran. Para quitarlo, vuelve a abrir este archivo."
}

try {
    New-Item -ItemType Directory -Force $Estado | Out-Null
    if ($Accion -eq "autoarranque") { Switch-Autoarranque; exit 0 }
    if ($Accion -eq "actualizar") {
        Set-Location $Raiz
        # Antes de parar nada: si la descarga falla, la aplicación sigue en marcha como estaba.
        Invoke-Paso "Descargando la última versión..." { git pull --ff-only }
        # El script descargado puede ser distinto del que está en marcha: arranca el nuevo.
        $orden = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$Raiz\scripts\windows.ps1`"", "iniciar", "-ComoAntes")
        if ($SinNavegador) { $orden += "-SinNavegador" }
        # Se espera solo a ese proceso: la API y la web heredan su salida y no la cierran nunca.
        $nuevo = Start-Process powershell.exe -ArgumentList $orden -NoNewWindow -PassThru
        $null = $nuevo.Handle  # sin esto, Windows PowerShell no guarda el código de salida
        $nuevo.WaitForExit()
        exit $nuevo.ExitCode
    }
    if ($Accion -eq "restaurar") {
        if (-not (Restore-Copia)) { exit 0 }
        $ComoAntes = $true
    }
    if ($ComoAntes) { $Movil = (Test-Path $Modo) -and ((Get-Content $Modo -Raw).Trim() -eq "movil") }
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
        # Al entrar en Windows, la wifi tarda unos segundos en conectarse.
        for ($i = 0; $ComoAntes -and $i -lt 20; $i++) {
            try { Get-RedLocal | Out-Null; break } catch { Start-Sleep -Seconds 3 }
        }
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
    Invoke-Paso "Comprobando la copia de seguridad..." { & $python -m app.core.backup }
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
    Set-Content $Modo $(if ($Movil) { "movil" } else { "pc" })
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
