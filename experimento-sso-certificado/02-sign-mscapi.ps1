# 02-sign-mscapi.ps1
# Experimento B, etapa 2 (RECOMENDADO no Windows): assina a `mensagem` capturada
# usando o certificado do A3 que está na loja do Windows (MSCAPI/CNG) — o mesmo
# caminho "NATIVE" que o PJe Office usa. O PIN é pedido pelo diálogo do token.
#
# Uso (com o token plugado):
#   pwsh -NoProfile -File 02-sign-mscapi.ps1
# Opcional: $env:PJE_CERT_THUMB para fixar o thumbprint do certificado.

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$statePath = Join-Path $here 'state.json'
if (-not (Test-Path $statePath)) { throw "state.json ausente. Rode antes: node 01-capture-challenge.mjs" }

$state = Get-Content $statePath -Raw | ConvertFrom-Json -AsHashtable
if (-not $state.mensagem) { throw "state.json sem 'mensagem'." }

# 1) selecionar o certificado
$now = Get-Date
if ($env:PJE_CERT_THUMB) {
  $cert = Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.Thumbprint -eq $env:PJE_CERT_THUMB } | Select-Object -First 1
} else {
  $cert = Get-ChildItem Cert:\CurrentUser\My |
    Where-Object { $_.HasPrivateKey -and $_.Issuer -match 'AC OAB' -and $_.NotAfter -gt $now } |
    Sort-Object NotAfter -Descending | Select-Object -First 1
}
if (-not $cert) { throw "nenhum certificado AC OAB valido com chave privada em CurrentUser\My" }
Write-Host ("[02] cert: {0} (ate {1}) thumb={2}" -f (($cert.Subject -split ',')[0]), $cert.NotAfter.ToString('yyyy-MM-dd'), $cert.Thumbprint)

# 2) assinar a mensagem (UTF-8) com MD5withRSA / PKCS#1 — PODE abrir o dialogo de PIN
$rsa = [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($cert)
if (-not $rsa) { throw "nao foi possivel obter a chave privada RSA (token plugado? PIN?)" }
$algName = if ($env:PJE_SIG_ALG) { $env:PJE_SIG_ALG.ToUpper() } else { 'MD5' }
$hashAlg = switch ($algName) {
  'MD5'    { [System.Security.Cryptography.HashAlgorithmName]::MD5 }
  'SHA1'   { [System.Security.Cryptography.HashAlgorithmName]::SHA1 }
  'SHA256' { [System.Security.Cryptography.HashAlgorithmName]::SHA256 }
  'SHA384' { [System.Security.Cryptography.HashAlgorithmName]::SHA384 }
  'SHA512' { [System.Security.Cryptography.HashAlgorithmName]::SHA512 }
  default  { throw "PJE_SIG_ALG invalido: $algName" }
}
Write-Host ("[02] algoritmo de assinatura: {0}withRSA" -f $algName)
$bytes = [System.Text.Encoding]::UTF8.GetBytes([string]$state.mensagem)
Write-Host "[02] assinando (o token pode pedir o PIN)..."
$sig = $rsa.SignData($bytes, $hashAlg, [System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
$assinatura64 = [Convert]::ToBase64String($sig)

# 3) cadeia de certificados
$chain = New-Object System.Security.Cryptography.X509Certificates.X509Chain
$chain.ChainPolicy.RevocationMode = 'NoCheck'
$null = $chain.Build($cert)
$leafDer = $cert.RawData
$certChain64_leaf = [Convert]::ToBase64String($leafDer)
$all = New-Object System.Collections.Generic.List[byte]
foreach ($el in $chain.ChainElements) { $all.AddRange($el.Certificate.RawData) }
$certChain64_chain = [Convert]::ToBase64String($all.ToArray())

# variantes PEM (o servidor parseia como certificado; base64(DER) deu "Empty input")
$leafPem = $cert.ExportCertificatePem()
$sb = New-Object System.Text.StringBuilder
foreach ($el in $chain.ChainElements) { [void]$sb.AppendLine($el.Certificate.ExportCertificatePem()) }
$certChainPem = $sb.ToString().TrimEnd()

# 4) gravar no state.json (merge)
$state['signedAt']          = (Get-Date).ToString('o')
$state['algoritmo']         = "$($algName)withRSA"
$state['source']            = 'mscapi'
$state['certThumb']         = $cert.Thumbprint
$state['certSubject']       = ($cert.Subject -split ',')[0]
$state['assinatura64']      = $assinatura64
$state['certChain64']       = $certChain64_leaf     # default do 03-submit
$state['certChain64_leaf']  = $certChain64_leaf
$state['certChain64_chain'] = $certChain64_chain
$state['certLeafPem']       = $leafPem
$state['certChainPem']      = $certChainPem
$state['certCount']         = $chain.ChainElements.Count
($state | ConvertTo-Json -Depth 12) | Set-Content -Path $statePath -Encoding UTF8

Write-Host ("[02] OK. assinatura {0} bytes, cadeia {1} certs -> state.json" -f $sig.Length, $chain.ChainElements.Count)
Write-Host "[02] Proximo: node 03-submit.mjs"
