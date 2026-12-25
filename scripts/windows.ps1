# Arranca o para DARTAN TRADE en Windows sin Docker, con SQLite y caché en memoria.
# Con -Movil también se puede abrir desde los dispositivos de la misma red wifi.
# restaurar: vuelve a una copia de seguridad. actualizar: descarga la última versión y arranca como la vez anterior.
# remoto: deja entrar desde fuera de casa a los dispositivos de tu cuenta de Tailscale. Con -Quitar, lo apaga.
# contrasena: da un código para poner otra contraseña si se ha olvidado.
# autoarranque: enciende o apaga el arranque al entrar en Windows.
# vigilar: lo arranca iniciar. Vuelve a poner en marcha lo que se caiga y evita que el PC se suspenda solo.
param(
    [ValidateSet("iniciar", "parar", "restaurar", "actualizar", "remoto", "contrasena", "autoarranque", "vigilar")][string]$Accion = "iniciar",
    [switch]$SinNavegador, [switch]$Movil, [switch]$ComoAntes, [switch]$Quitar, [string]$Copia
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
$Remoto = Join-Path $Estado "remoto.txt"
$Tailscale = Join-Path $env:ProgramFiles "Tailscale\tailscale.exe"
# Enlace propio (carpeta enlace/): si está, sustituye a la aplicación de Tailscale y no pide permisos de administrador.
$Enlace = Join-Path $Estado "enlace"
$ProgramaEnlace = Join-Path $Enlace "enlace.exe"
$Copias = Join-Path $Backend "backups"
$Entorno = Join-Path $Estado "entorno.json"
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
    $lista = @(Get-Content $Procesos -Raw | ConvertFrom-Json | ForEach-Object { $_ })
    foreach ($p in $lista) {
        # Windows reutiliza los identificadores: la hora de inicio confirma que es el nuestro.
        if (Get-Vivo $p) { taskkill.exe /PID $p.id /T /F | Out-Null }
    }
    # Hasta que no se cierran del todo, no sueltan los puertos.
    for ($i = 0; $i -lt 20 -and @($lista | Where-Object { Get-Vivo $_ }); $i++) { Start-Sleep -Milliseconds 500 }
    Remove-Item $Procesos
}

# Windows vacía estos registros al arrancar: los de antes explican por qué se paró.
function Save-Registros([string]$Nombre) {
    foreach ($r in $Nombre, "$Nombre-errores") {
        if (Test-Path "$Estado\$r.log") { Copy-Item "$Estado\$r.log" "$Estado\$r-anterior.log" -Force }
    }
}

function Start-Servicio([string]$Nombre, [string]$Programa, [string[]]$Argumentos, [string]$Carpeta) {
    Save-Registros $Nombre
    $p = Start-Process $Programa -ArgumentList $Argumentos -WorkingDirectory $Carpeta -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $Estado "$Nombre.log") -RedirectStandardError (Join-Path $Estado "$Nombre-errores.log")
    [pscustomobject]@{ nombre = $Nombre; id = $p.Id; inicio = $p.StartTime.Ticks.ToString(); programa = $Programa; argumentos = $Argumentos; carpeta = $Carpeta }
}

# Lo crea Windows, no este programa. Si se arrancó desde otra aplicación y esa se cierra o se actualiza, se lleva
# por delante la API y la web, pero no al vigilante, que las vuelve a poner en marcha.
function Start-Vigilante {
    # Un proceso creado así no hereda las variables: las lee de aquí.
    $variables = @{}
    Get-ChildItem env: | Where-Object { $_.Name -like "DARTAN_*" -or $_.Name -in "BACKEND_URL", "PYTHONUTF8", "Path" } | ForEach-Object { $variables[$_.Name] = $_.Value }
    ConvertTo-Json $variables | Set-Content $Entorno -Encoding UTF8
    $argumentos = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$Raiz\scripts\windows.ps1`"", "vigilar")
    try {
        Save-Registros "vigilante"
        $orden = "cmd.exe /d /c `"powershell.exe $($argumentos -join ' ') > `"$Estado\vigilante.log`" 2> `"$Estado\vigilante-errores.log`"`""
        $oculta = New-CimInstance -ClassName Win32_ProcessStartup -Namespace root/cimv2 -ClientOnly -Property @{ ShowWindow = [uint16]0 }
        $nuevo = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $orden; CurrentDirectory = $Raiz; ProcessStartupInformation = $oculta }
        if ($nuevo.ReturnValue -ne 0) { throw "Windows ha respondido $($nuevo.ReturnValue)" }
        $p = Get-Process -Id $nuevo.ProcessId
        [pscustomobject]@{ nombre = "vigilante"; id = $p.Id; inicio = $p.StartTime.Ticks.ToString() }
    } catch {
        Write-Host "El vigilante no se ha podido arrancar aparte: $($_.Exception.Message)"
        Start-Servicio "vigilante" "powershell.exe" $argumentos $Raiz
    }
}

function Get-Vivo($Servicio) {
    $vivo = Get-Process -Id $Servicio.id -ErrorAction SilentlyContinue
    # Mientras se cierra sigue en la lista, pero ya sin hora de inicio.
    if ($vivo -and $vivo.StartTime -and $vivo.StartTime.Ticks.ToString() -eq $Servicio.inicio) { $vivo }
}

# Cada 30 segundos comprueba que todo sigue en marcha. Si la aplicación no contesta en unos 2 minutos, también la reinicia.
function Watch-Dartan {
    if (Test-Path $Entorno) {
        (Get-Content $Entorno -Raw -Encoding UTF8 | ConvertFrom-Json).PSObject.Properties | ForEach-Object { Set-Item "env:$($_.Name)" $_.Value }
    }
    Add-Type -Namespace Dartan -Name Energia -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
    [Dartan.Energia]::SetThreadExecutionState([uint32]"0x80000001") | Out-Null  # sin suspender el PC; la pantalla sí se apaga
    $fallos = 0
    $reinicios = @()
    while ($true) {
        Start-Sleep -Seconds 30
        try {
            $lista = @(Get-Content $Procesos -Raw | ConvertFrom-Json | ForEach-Object { $_ })
            try {
                Invoke-WebRequest "http://127.0.0.1:$PuertoApi/api/health" -UseBasicParsing -TimeoutSec 15 | Out-Null
                $fallos = 0
            } catch { $fallos++ }
            $cambia = $false
            for ($i = 0; $i -lt $lista.Count; $i++) {
                $s = $lista[$i]
                if ($s.nombre -eq "vigilante") { continue }
                $vivo = Get-Vivo $s
                if ($vivo -and -not ($s.nombre -eq "api" -and $fallos -ge 4)) { continue }
                if ($vivo) { taskkill.exe /PID $s.id /T /F | Out-Null; Start-Sleep -Seconds 2 }
                $reinicios = @($reinicios | Where-Object { $_ -gt (Get-Date).AddMinutes(-10) })
                if ($reinicios.Count -ge 5) { Start-Sleep -Seconds 300 }  # algo la tumba siempre: sin insistir
                $reinicios += Get-Date
                $lista[$i] = Start-Servicio $s.nombre $s.programa @($s.argumentos) $s.carpeta
                Write-Output "$(Get-Date -Format s) $($s.nombre) $(if ($vivo) { 'no contestaba' } else { 'se había parado' }): en marcha otra vez"
                $fallos = 0
                $cambia = $true
            }
            if ($cambia) { ConvertTo-Json $lista -Depth 4 | Set-Content $Procesos }
        } catch { Write-Output "$(Get-Date -Format s) $($_.Exception.Message)" }
    }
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

# Ejecuta Tailscale y, si pide abrir una página para iniciar sesión, la abre.
function Invoke-Tailscale([string]$Argumentos) {
    $abierta = $false
    # Tailscale escribe por la salida de errores aunque vaya bien: cmd las une sin que PowerShell pare.
    cmd.exe /d /c "`"$Tailscale`" $Argumentos 2>&1" | ForEach-Object {
        Write-Host $_
        if (-not $abierta -and "$_" -match "https://login\.tailscale\.com/\S+") {
            $abierta = $true
            Start-Process $Matches[0]
        }
    }
    if ($LASTEXITCODE -ne 0) { throw "Tailscale no ha podido terminar. Vuelve a abrir remoto.cmd." }
}

function Get-EstadoTailscale {
    try { (cmd.exe /d /c "`"$Tailscale`" status --json 2>nul" | Out-String | ConvertFrom-Json).BackendState } catch { $null }
}

# Instala Tailscale si falta, espera a que la persona inicie sesión y devuelve la dirección del PC en su red privada.
function Connect-Tailscale {
    if (-not (Test-Path $Tailscale)) {
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw "Instala Tailscale desde https://tailscale.com/download y vuelve a abrir remoto.cmd." }
        Write-Host "Windows va a pedir permiso para instalar Tailscale. Pulsa Sí."
        # Sin tubería ni -Wait: el icono de Tailscale se queda abierto y la orden no terminaría.
        $p = Start-Process winget.exe -NoNewWindow -PassThru -ArgumentList "install --id Tailscale.Tailscale --exact --source winget --accept-source-agreements --accept-package-agreements"
        $p.WaitForExit()
        if (-not (Test-Path $Tailscale)) { throw "Tailscale no se ha instalado. Vuelve a abrir remoto.cmd y pulsa Sí cuando Windows lo pida." }
    }
    for ($i = 0; $i -lt 30 -and (Get-EstadoTailscale) -in $null, "NoState", "Starting"; $i++) { Start-Sleep -Seconds 1 }
    if ((Get-EstadoTailscale) -ne "Running") {
        Write-Host "Inicia sesión en la página que se abre, con la misma cuenta que en el móvil." -ForegroundColor Green
        Invoke-Tailscale "up --unattended --timeout=10m"
    } else {
        Invoke-Tailscale "set --unattended"
    }
    $salida = cmd.exe /d /c "`"$Tailscale`" ip -4 2>&1" | Out-String
    if ($salida -notmatch "(?m)^\s*(100\.\d+\.\d+\.\d+)\s*$") { throw "Tailscale no ha dado una dirección a este PC. Vuelve a abrir remoto.cmd. Respuesta: $salida" }
    $ip = $Matches[1]
    $ip
}

function Stop-Enlace {
    foreach ($p in @(Get-Process enlace -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $ProgramaEnlace })) {
        Stop-Process $p -Force
        $p.WaitForExit(10000) | Out-Null
    }
}

function Disable-Remoto {
    Stop-Enlace
    if (Test-Path $Enlace) { Remove-Item $Enlace -Recurse }
    if (Test-Path $Remoto) { Remove-Item $Remoto }
    if (Test-Path $Tailscale) { cmd.exe /d /c "`"$Tailscale`" serve --tcp=$PuertoWeb off 2>&1" | Out-Host }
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
    if ($Accion -eq "vigilar") { Watch-Dartan }
    if ($Accion -eq "autoarranque") { Switch-Autoarranque; exit 0 }
    if ($Accion -eq "contrasena") {
        Set-Location $Backend
        $codigo = & (Join-Path $Backend ".venv\Scripts\python.exe") -m app.core.reset
        if ($LASTEXITCODE -ne 0) { throw "No se ha podido crear el código." }
        Write-Host "En la pantalla de inicio de sesión, pulsa 'He olvidado mi contraseña' y escribe este código:"
        Write-Host "    $codigo" -ForegroundColor Green
        Write-Host "Sirve una sola vez, durante una hora. No se lo des a nadie."
        exit 0
    }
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
    if ($Accion -eq "remoto") {
        if ($Quitar) {
            Disable-Remoto
            Write-Host "Ya no se puede entrar desde fuera de casa."
            exit 0
        }
        if (Test-Path $ProgramaEnlace) {
            Write-Host "El acceso desde fuera ya está preparado, sin instalar Tailscale en este PC."
            if (Test-Path $Remoto) { Write-Host "En el móvil, con Tailscale encendido, escribe: $((Get-Content $Remoto -Raw).Trim().Substring(7))" -ForegroundColor Green }
            else { Write-Host "Falta iniciar sesión: abre el enlace de $Enlace\entrar.txt" }
            exit 0
        }
        # Antes de parar nada: si algo falla, la aplicación sigue en marcha como estaba.
        Set-Content $Remoto "http://$(Connect-Tailscale):$PuertoWeb"
        $ComoAntes = $true
    }
    if ($ComoAntes) { $Movil = (Test-Path $Modo) -and ((Get-Content $Modo -Raw).Trim() -eq "movil") }
    Stop-Dartan
    if ($Accion -eq "parar") { Write-Host "DARTAN TRADE está parado."; exit 0 }

    if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw "Hace falta Node.js 22 o posterior: https://nodejs.org" }
    foreach ($puerto in $PuertoWeb, $PuertoApi) {
        # Tailscale escucha en su propia dirección (100.x) y no estorba.
        if (Get-NetTCPConnection -LocalPort $puerto -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalAddress -in "0.0.0.0", "::", "127.0.0.1", "::1" }) {
            throw "Otro programa ya usa el puerto $puerto."
        }
    }

    $escucha = "127.0.0.1"
    $origenes = @($Url, "http://127.0.0.1:$PuertoWeb")
    $urlRemota = if (Test-Path $Remoto) { (Get-Content $Remoto -Raw).Trim() }
    if ($urlRemota) {
        $origenes += $urlRemota
        $env:DARTAN_REMOTE_URL = $urlRemota
    }
    if ($Movil) {
        # Al entrar en Windows, la wifi tarda unos segundos en conectarse.
        for ($i = 0; $ComoAntes -and $i -lt 20; $i++) {
            try { Get-RedLocal | Out-Null; break } catch { Start-Sleep -Seconds 3 }
        }
        $urlMovil = "http://$(Get-RedLocal):$PuertoWeb"
        Enable-AccesoMovil
        $escucha = "0.0.0.0"
        $origenes += $urlMovil
        $env:DARTAN_MOBILE_URL = $urlMovil
    }
    if ($Movil -or $urlRemota) { $env:DARTAN_ALLOWED_ORIGINS = $origenes -join "," }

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
    ConvertTo-Json $lista -Depth 4 | Set-Content $Procesos
    if ($Movil -or $urlRemota) {
        # Sin cuenta, cualquiera de la red podría crearla: se comprueba antes de abrir la web.
        Wait-Respuesta "http://127.0.0.1:$PuertoApi/api/health"
        if ((Invoke-RestMethod "http://127.0.0.1:$PuertoApi/api/auth/state").setup_required) {
            Stop-Dartan
            if ($urlRemota) { Disable-Remoto }
            throw "Abre primero iniciar.cmd y crea tu cuenta. Después abre movil.cmd o remoto.cmd."
        }
    }
    $lista += Start-Servicio "web" (Get-Command node).Source @("node_modules/next/dist/bin/next", "start", "-H", $escucha, "-p", $PuertoWeb) $Frontend
    ConvertTo-Json $lista -Depth 4 | Set-Content $Procesos

    Wait-Respuesta "http://127.0.0.1:$PuertoWeb/api/health"
    if (Test-Path $ProgramaEnlace) {
        # Puede venir de antes, arrancado aparte: solo debe haber uno.
        Stop-Enlace
        $lista += Start-Servicio "enlace" $ProgramaEnlace @("-dir", "`"$Enlace`"", "-direccion", "`"$Remoto`"") $Enlace
        ConvertTo-Json $lista -Depth 4 | Set-Content $Procesos
    }
    # El primero de la lista: al parar, tiene que caer antes que lo que vigila.
    $lista = @(Start-Vigilante) + $lista
    ConvertTo-Json $lista -Depth 4 | Set-Content $Procesos
    Set-Content $Modo $(if ($Movil) { "movil" } else { "pc" })
    Write-Host "DARTAN TRADE está en marcha en $Url"
    if ($Movil) {
        Write-Host ""
        Write-Host "En el móvil, conectado a la misma wifi, escribe esta dirección:" -ForegroundColor Green
        Write-Host "    $urlMovil" -ForegroundColor Green
        Write-Host "También la tienes en Ajustes. Esta ventana se puede cerrar."
    }
    if ($Accion -eq "remoto") {
        # La web sigue escuchando solo en este PC: Tailscale le pasa las conexiones de los dispositivos de la cuenta.
        Invoke-Tailscale "serve --bg --tcp=$PuertoWeb tcp://127.0.0.1:$PuertoWeb"
        Write-Host ""
        Write-Host "En el móvil, con Tailscale encendido, escribe esta dirección en la app:" -ForegroundColor Green
        Write-Host "    $($urlRemota.Substring(7))" -ForegroundColor Green
        Write-Host "Sirve en casa y fuera. También la tienes en Ajustes. Esta ventana se puede cerrar."
    }
    if (-not $SinNavegador) { Start-Process $Url }
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
