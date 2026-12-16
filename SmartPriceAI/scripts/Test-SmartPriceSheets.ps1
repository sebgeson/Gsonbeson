<# Run the read-only Sheets doctor using SmartPrice's local Windows OAuth grant. #>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9_-]{20,128}$')][string]$SpreadsheetId,
    [string]$ProjectRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$ClientJson = (Join-Path $HOME 'Downloads\smartprice-oauth.json'),
    [string]$EncryptedGrant = (Join-Path $env:LOCALAPPDATA 'SmartPriceAI\google-sheets-oauth.dpapi'),
    [string]$Python = 'python.exe'
)

$ErrorActionPreference = 'Stop'
$stage = 'Windows requirement'
$child = $null
$start = $null
$secret = $null
$exitCode = 1
try {
    if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) { throw 'Windows required' }
    $stage = 'project files'
    $root = (Get-Item -LiteralPath $ProjectRoot).FullName
    if (!(Test-Path -LiteralPath (Join-Path $root 'src\cli.py') -PathType Leaf)) { throw 'Missing CLI' }

    $stage = 'Desktop OAuth client file'
    $client = (Get-Content -Raw -LiteralPath $ClientJson | ConvertFrom-Json).installed
    if ($client.auth_uri -cne 'https://accounts.google.com/o/oauth2/auth' -or
        $client.token_uri -cne 'https://oauth2.googleapis.com/token' -or
        $client.client_id -notmatch '^[A-Za-z0-9._-]+\.apps\.googleusercontent\.com$' -or
        !$client.client_secret) { throw 'Not a supported Google Desktop client' }

    $stage = 'Python runtime'
    $executable = (Get-Command -Name $Python -CommandType Application | Select-Object -First 1).Source
    if (!$executable) { throw 'Python not found' }
    $start = [Diagnostics.ProcessStartInfo]::new()
    $start.FileName = $executable
    $start.WorkingDirectory = $root
    $start.UseShellExecute = $false
    foreach ($arg in @('-I', '-B', '-c', 'import runpy,sys; sys.path.insert(0,"."); runpy.run_module("src.cli",run_name="__main__")', 'doctor', '--sheets', 'domestic')) {
        $start.ArgumentList.Add($arg)
    }

    $stage = 'encrypted Google grant for this Windows user'
    $secret = ConvertTo-SecureString (Get-Content -Raw -LiteralPath $EncryptedGrant)
    $start.Environment['GOOGLE_CLIENT_ID'] = $client.client_id
    $start.Environment['GOOGLE_CLIENT_SECRET'] = $client.client_secret
    $start.Environment['GOOGLE_REFRESH_TOKEN'] = [Net.NetworkCredential]::new('', $secret).Password
    $start.Environment['SMARTPRICE_SPREADSHEET_ID'] = $SpreadsheetId

    $stage = 'SmartPrice doctor'
    try {
        $child = [Diagnostics.Process]::Start($start)
    } finally {
        foreach ($name in @('GOOGLE_CLIENT_ID', 'GOOGLE_CLIENT_SECRET', 'GOOGLE_REFRESH_TOKEN')) {
            [void]$start.Environment.Remove($name)
        }
    }
    if (!$child.WaitForExit(90000)) {
        $child.Kill()
        $child.WaitForExit()
        throw 'Doctor timed out'
    }
    $exitCode = $child.ExitCode
} catch {
    [Console]::Error.WriteLine("SmartPrice: stopped at $stage. No credential values displayed.")
} finally {
    if ($secret) { $secret.Dispose() }
    if ($child) { $child.Dispose() }
}
exit $exitCode
