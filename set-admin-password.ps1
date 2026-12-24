# Tao tai khoan admin cua dashboard, hoac doi mat khau. Co hieu luc ngay.
param([string]$Username)
$ErrorActionPreference = 'Stop'
if (-not $Username) { $Username = Read-Host 'Ten dang nhap, de trong = admin (3-32 ky tu: chu, so, . _ -)' }
if (-not $Username) { $Username = 'admin' }

function Read-Secret($Prompt) {
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR((Read-Host $Prompt -AsSecureString))
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}
$password = Read-Secret 'Mat khau (toi thieu 8 ky tu)'
if ($password -cne (Read-Secret 'Nhap lai mat khau')) { Write-Host 'Hai lan nhap khong giong nhau. Chua thay doi gi.'; exit 1 }

# Mat khau di qua stdin dang base64: khong nam tren dong lenh, khong hong dau tieng Viet.
$encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($password))
$account = $encoded | docker exec -i -e "NEW_ADMIN_USERNAME=$Username" token-ledger-api python -m backend.admin_auth
if ($LASTEXITCODE -ne 0 -or -not $account) { Write-Host 'Khong tao duoc tai khoan. Chua thay doi gi.'; exit 1 }

$folder = Join-Path $PSScriptRoot '.local\admin'
New-Item -ItemType Directory -Force $folder | Out-Null
[IO.File]::WriteAllText((Join-Path $folder 'account.json'), "$account", (New-Object Text.UTF8Encoding $false))
Write-Host "Da dat mat khau cho '$Username'. Dang nhap tren dashboard duoc ngay."
