<#
.SYNOPSIS
  Creates a self-signed TLS certificate for local/staging use in nginx/certs.

.DESCRIPTION
  Runs OpenSSL inside a throwaway container (no local OpenSSL install needed)
  and writes nginx/certs/fullchain.pem and nginx/certs/privkey.pem.
  For a public domain use a CA-issued certificate instead (see DOCKER.md).

.EXAMPLE
  .\nginx\generate-dev-cert.ps1
  .\nginx\generate-dev-cert.ps1 -ServerName plusops.local -Force
#>
param(
    [string]$ServerName = "localhost",
    [int]$Days = 825,
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$certDir = Join-Path $PSScriptRoot "certs"
New-Item -ItemType Directory -Force -Path $certDir | Out-Null

$cert = Join-Path $certDir "fullchain.pem"
$key = Join-Path $certDir "privkey.pem"
if (((Test-Path $cert) -or (Test-Path $key)) -and -not $Force) {
    throw "Certificate already exists in $certDir. Re-run with -Force to replace it."
}

$san = "subjectAltName=DNS:$ServerName"
if ($ServerName -eq "localhost") { $san += ",IP:127.0.0.1,IP:0:0:0:0:0:0:0:1" }

docker run --rm -v "${certDir}:/certs" alpine/openssl req -x509 -newkey rsa:2048 -nodes `
    -days $Days -sha256 `
    -keyout /certs/privkey.pem -out /certs/fullchain.pem `
    -subj "/CN=$ServerName/O=PlusOps local" `
    -addext $san `
    -addext "basicConstraints=critical,CA:FALSE" `
    -addext "keyUsage=critical,digitalSignature,keyEncipherment" `
    -addext "extendedKeyUsage=serverAuth"
if ($LASTEXITCODE -ne 0) { throw "OpenSSL container failed." }

Write-Host "Created $cert and $key for '$ServerName' (valid $Days days)."
Write-Host "To trust it in this Windows account's browsers, run:"
Write-Host "  certutil -user -addstore Root `"$cert`""
