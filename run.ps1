<#
    run.ps1 — lance Braise en un clic (ou un double-clic) sous Windows.
    A placer a la racine du dossier "braise" (a cote de docker-compose.yml).
#>

$ErrorActionPreference = "Stop"

# Se placer dans le dossier ou se trouve ce script, peu importe d'ou il est lance
Set-Location -Path $PSScriptRoot

Write-Host "== Braise ==" -ForegroundColor DarkYellow

# 1. Verifier que Docker est installe
$docker = Get-Command docker -ErrorAction SilentlyContinue
if (-not $docker) {
    Write-Host "Docker n'est pas installe ou pas dans le PATH." -ForegroundColor Red
    Write-Host "Installe Docker Desktop : https://www.docker.com/products/docker-desktop/"
    exit 1
}

# 2. Verifier que le moteur Docker tourne (Docker Desktop doit etre lance)
try {
    docker info *> $null
} catch {
    Write-Host "Docker est installe mais ne repond pas." -ForegroundColor Red
    Write-Host "Lance Docker Desktop, attends qu'il soit pret, puis relance ce script."
    exit 1
}

# 3. Verifier qu'on est bien dans le bon dossier
if (-not (Test-Path ".\docker-compose.yml")) {
    Write-Host "docker-compose.yml introuvable ici : $PSScriptRoot" -ForegroundColor Red
    Write-Host "Place run.ps1 a la racine du dossier braise, a cote de docker-compose.yml."
    exit 1
}

# 4. Construire et lancer le conteneur en arriere-plan
Write-Host "Construction et demarrage du conteneur..." -ForegroundColor DarkYellow
docker compose up --build -d

if ($LASTEXITCODE -ne 0) {
    Write-Host "Echec du demarrage. Regarde les logs ci-dessus." -ForegroundColor Red
    exit 1
}

# 5. Attendre que le serveur reponde (jusqu'a ~30s)
Write-Host "En attente que le serveur soit pret..." -ForegroundColor DarkYellow
$url = "http://localhost:8000"
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        $resp = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2
        if ($resp.StatusCode -eq 200) { $ready = $true; break }
    } catch {
        Start-Sleep -Seconds 1
    }
}

if ($ready) {
    Write-Host "Braise tourne sur $url" -ForegroundColor Green
    Start-Process $url
} else {
    Write-Host "Le conteneur est lance mais ne repond pas encore." -ForegroundColor Yellow
    Write-Host "Verifie manuellement dans un moment : $url"
    Write-Host "Logs : docker compose logs -f"
}

Write-Host ""
Write-Host "Pour arreter Braise : docker compose down" -ForegroundColor DarkGray
