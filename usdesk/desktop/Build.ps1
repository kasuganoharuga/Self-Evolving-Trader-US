param([switch]$Check,[switch]$Shortcut,[switch]$Stage)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$project=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$local=Join-Path $project 'usdesk\local'
$target=Join-Path $local 'Desktop'
$name='USDesk.exe'
if ($Stage) {
    if ($Check -or $Shortcut) { throw 'Stage builds cannot install shortcuts or run tests.' }
    $target=Join-Path $local 'DesktopUpdate'
}
if ($Check) {
    $target=Join-Path $local 'DesktopCheck'
    $name='USDeskCheck.exe'
}
$exe=Join-Path $target $name
$null=New-Item -ItemType Directory -Path $target -Force
$csc=Join-Path $env:windir 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $csc)) { throw 'The .NET Framework 4.x x64 compiler is required.' }
$version='1.0.4402.50'
$sdk=Join-Path $local 'WebViewSDK'
$null=New-Item -ItemType Directory -Path $sdk -Force
$archive=Join-Path $sdk "$version.zip"
if (-not (Test-Path -LiteralPath $archive)) {
    $uri="https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$version/microsoft.web.webview2.$version.nupkg"
    Invoke-WebRequest -UseBasicParsing -Uri $uri -OutFile $archive -TimeoutSec 60
}
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne 'CE932A5FC2E49A050839434EEC3D31F8FF0B7CB8E2FFCC79CB541B256F4B1F2B') {
    throw 'Unexpected WebView2 package digest.'
}
$files=Join-Path $sdk $version
Expand-Archive -LiteralPath $archive -DestinationPath $files -Force
foreach ($path in 'lib\net462\Microsoft.Web.WebView2.Core.dll','lib\net462\Microsoft.Web.WebView2.WinForms.dll','runtimes\win-x64\native\WebView2Loader.dll') {
    $src=Join-Path $files $path
    $sig=Get-AuthenticodeSignature -LiteralPath $src
    if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'CN=Microsoft Corporation,') { throw "Failed signature check on $path" }
    Copy-Item -LiteralPath $src -Destination $target -Force
}
foreach ($doc in 'LICENSE.txt','NOTICE.txt') {
    Copy-Item -LiteralPath (Join-Path $files $doc) -Destination (Join-Path $target "WebView2-$doc") -Force
}
$icon=Join-Path $target 'USDesk.ico'
$builder=Join-Path $sdk 'IconBuilder.exe'
& $csc /nologo /target:exe /platform:x64 /reference:System.Drawing.dll "/out:$builder" (Join-Path $PSScriptRoot 'Icon.cs')
if ($LASTEXITCODE -ne 0) { throw 'Could not compile the icon builder.' }
& $builder $icon
if ($LASTEXITCODE -ne 0) { throw 'Could not render the icon.' }
$options=@('/nologo','/target:winexe','/platform:x64','/codepage:65001','/optimize+',"/out:$exe","/win32icon:$icon",
    "/win32manifest:$PSScriptRoot\app.manifest",'/reference:System.Windows.Forms.dll','/reference:System.Drawing.dll',
    '/reference:System.Runtime.Serialization.dll','/reference:System.Net.Http.dll',
    "/reference:$target\Microsoft.Web.WebView2.Core.dll","/reference:$target\Microsoft.Web.WebView2.WinForms.dll",
    '/reference:Microsoft.CSharp.dll',"$PSScriptRoot\USDesk.cs","$PSScriptRoot\Host.cs","$PSScriptRoot\Startup.cs")
if ($Check) { $options+=@('/define:DESK_TEST',"$PSScriptRoot\WindowTests.cs") }
& $csc @options
if ($LASTEXITCODE -ne 0) { throw 'Desktop build failed.' }
Write-Output "Built $exe"
if ($Check) {
    $p=Start-Process -FilePath $exe -ArgumentList '--tray' -WorkingDirectory $project -WindowStyle Hidden -PassThru
    if (-not $p.WaitForExit(65000)) { throw 'Desktop test timed out.' }
    Get-Content -LiteralPath (Join-Path $target 'result.txt') -Encoding UTF8
    if ($p.ExitCode -ne 0) { throw "Desktop test failed ($($p.ExitCode))." }
} elseif ($Shortcut) {
    $label=-join ([char[]](0x7f8e,0x80a1,0x5de5,0x4f5c,0x53f0))
    $desktop=[Environment]::GetFolderPath('DesktopDirectory')
    $lnk=Join-Path $desktop "$label.lnk"
    $shell=New-Object -ComObject WScript.Shell
    $item=$shell.CreateShortcut($lnk)
    if ((Test-Path -LiteralPath $lnk) -and $item.TargetPath -ne $exe) { throw 'An unrelated shortcut already uses this name.' }
    $item.TargetPath=$exe
    $item.WorkingDirectory=$project
    $item.IconLocation="$exe,0"
    $item.Description="Self-Evolving Trader - $label"
    $item.WindowStyle=1
    $item.Save()
    Write-Output "Shortcut: $lnk"
}
