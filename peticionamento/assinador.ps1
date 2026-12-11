# assinador.ps1 — assina com o certificado A3 da loja do Windows (MSCAPI/CNG), o mesmo
# caminho "NATIVE" usado pelo PJe Office. O PIN é pedido pelo diálogo do token.
#
# Entrada (stdin, JSON):
#   { "modo": "dados"|"hash", "itens": ["<base64>", ...], "thumb": "<opcional>" }
#     modo "dados": cada item é a mensagem; assina MD5withRSA (login SSO)
#     modo "hash" : cada item é um hash MD5 pronto (16 bytes); assina o DigestInfo MD5
#                   (= "ASN1MD5withRSA" do PJe Office, documentos)
# Saída (stdout, JSON):
#   { "assinaturas": ["<base64>", ...], "cadeia": ["<base64 DER>", ... folha->raiz],
#     "titular": "...", "validade": "yyyy-MM-dd", "thumb": "..." }

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$req = [Console]::In.ReadToEnd() | ConvertFrom-Json
$now = Get-Date
$thumb = if ($req.thumb) { $req.thumb } else { $env:PJE_CERT_THUMB }
$validos = @(Get-ChildItem Cert:\CurrentUser\My |
  Where-Object { $_.HasPrivateKey -and $_.NotAfter -gt $now -and $_.NotBefore -lt $now })
if ($thumb) {
  $cert = $validos | Where-Object { $_.Thumbprint -eq $thumb } | Select-Object -First 1
  if (-not $cert) { throw "o certificado $thumb não está disponível, vencido ou sem chave privada (token plugado?)" }
} else {
  $oab = @($validos | Where-Object { $_.Issuer -match 'AC OAB' })
  if ($oab.Count -eq 0) { throw "nenhum certificado AC OAB válido com chave privada em CurrentUser\My (token plugado?)" }
  if ($oab.Count -gt 1) {
    $lista = ($oab | ForEach-Object { "$($_.Thumbprint) ($((($_.Subject -split ',')[0])), até $($_.NotAfter.ToString('yyyy-MM-dd')))" }) -join '; '
    throw "há $($oab.Count) certificados AC OAB válidos; defina PJE_CERT_THUMB com o do advogado: $lista"
  }
  $cert = $oab[0]
}

$rsa = [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($cert)
if (-not $rsa) { throw "não foi possível obter a chave privada RSA (token plugado? PIN?)" }

$md5 = [System.Security.Cryptography.HashAlgorithmName]::MD5
$pad = [System.Security.Cryptography.RSASignaturePadding]::Pkcs1
$sigs = New-Object System.Collections.Generic.List[string]
foreach ($item in $req.itens) {
  $bytes = [Convert]::FromBase64String($item)
  if ($req.modo -eq 'hash') {
    if ($bytes.Length -ne 16) { throw "hash MD5 deve ter 16 bytes (veio $($bytes.Length))" }
    $sig = $rsa.SignHash($bytes, $md5, $pad)
  } elseif ($req.modo -eq 'dados') {
    $sig = $rsa.SignData($bytes, $md5, $pad)
  } else { throw "modo inválido: $($req.modo)" }
  $sigs.Add([Convert]::ToBase64String($sig))
}

$chain = New-Object System.Security.Cryptography.X509Certificates.X509Chain
$chain.ChainPolicy.RevocationMode = 'NoCheck'
$null = $chain.Build($cert)
$cadeia = @($chain.ChainElements | ForEach-Object { [Convert]::ToBase64String($_.Certificate.RawData) })
$raiz = $chain.ChainElements[$chain.ChainElements.Count - 1].Certificate
if ($cadeia.Count -lt 2 -or $raiz.Subject -ne $raiz.Issuer) {
  $st = ($chain.ChainStatus | ForEach-Object { $_.StatusInformation.Trim() }) -join ' | '
  throw "cadeia do certificado incompleta ($($cadeia.Count) elemento(s)); instale as ACs ICP-Brasil/OAB. $st"
}

[pscustomobject]@{
  assinaturas = $sigs.ToArray()
  cadeia      = $cadeia
  titular     = ($cert.Subject -split ',')[0]
  validade    = $cert.NotAfter.ToString('yyyy-MM-dd')
  thumb       = $cert.Thumbprint
} | ConvertTo-Json -Depth 4 -Compress
