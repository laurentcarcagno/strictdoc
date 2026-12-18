<#
.SYNOPSIS
  Build the StrictDoc desktop application for Windows and its MSI package.

.DESCRIPTION
  Runs on Windows 10 or 11, from any folder:

    powershell -ExecutionPolicy Bypass -File build_windows_msi.ps1

  1. developer\desktop\windows\build_installer.ps1 -SkipInstaller builds the
     folder of the application: virtual environment, PyInstaller, the two
     programs strictdoc.exe and strictdoc-desktop.exe, and the tools
     (headless Chrome, chromedriver, html2pdf4doc, MinGit), each download
     checked by its SHA-256 sum.
  2. WiX Toolset 5 compiles developer\desktop\windows\strictdoc-desktop.wxs
     into strictdoc-desktop-<version>.msi. The package installs for one
     user, without administrator rights, in %LOCALAPPDATA%\Programs\StrictDoc,
     with a "StrictDoc" shortcut in the Start menu.
  3. Signing, only with -SignCertificate (off by default, decision D-27).

  WiX is installed by the script as a local .NET tool in WorkDir\wix: only
  the .NET SDK 6 or later is needed for it.

.PARAMETER WorkDir
  Where the virtual environment, the build, the downloads and WiX go.
  Default: build\windows in the repository.
.PARAMETER OutputDir
  Where the MSI package goes. Default: build\windows\dist in the
  repository (ignored by Git).
.PARAMETER Python
  A Python 3.10 to 3.13 (pythonnet, needed by pywebview, has no wheel for
  the newest versions). Default: the py launcher with 3.12.
.PARAMETER WixVersion
  The version of WiX Toolset to install. Default: 5.0.2.
.PARAMETER SignCertificate
  A path to a .pfx file, or the thumbprint of a certificate of the store.
  Without it, nothing is signed. The password of a .pfx file is read from
  the variable STRICTDOC_SIGN_PASSWORD, never from the command line.
.PARAMETER SkipApplicationBuild
  Reuse the application folder already in WorkDir\application and only make
  the MSI package.
#>
param(
    [string]$WorkDir = "$PSScriptRoot\build\windows",
    [string]$OutputDir = "$PSScriptRoot\build\windows\dist",
    [string]$Python = "py -3.12",
    [string]$WixVersion = "5.0.2",
    [string]$SignCertificate = "",
    [switch]$SkipApplicationBuild
)

$ErrorActionPreference = "Stop"
$RepoPath = $PSScriptRoot
$WindowsDir = Join-Path $RepoPath "developer\desktop\windows"
$AppDir = Join-Path $WorkDir "application"
$WixDir = Join-Path $WorkDir "wix"
$Wix = Join-Path $WixDir "wix.exe"

function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    Write-Host ">> $Program $($Arguments -join ' ')"
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Failed ($LASTEXITCODE): $Program $($Arguments -join ' ')"
    }
}

function Get-PackageVersion {
    # The version of strictdoc\__init__.py, cut to the three numbers that an
    # MSI accepts (0.30.2rc1 gives 0.30.2).
    $Line = Select-String -Path "$RepoPath\strictdoc\__init__.py" `
        -Pattern '^__version__ = "(\d+)\.(\d+)\.(\d+)'
    if ($null -eq $Line) { throw "No __version__ in strictdoc\__init__.py." }
    $Groups = $Line.Matches[0].Groups
    return "$($Groups[1].Value).$($Groups[2].Value).$($Groups[3].Value)"
}

function Assert-WixPrerequisite {
    # Checked before the build of the application, which takes minutes.
    if (Test-Path $Wix) { return }
    if ($null -eq (Get-Command dotnet -ErrorAction SilentlyContinue)) {
        throw ("dotnet not found. Install the .NET SDK 6 or later for WiX " +
            "(winget install Microsoft.DotNet.SDK.8), open a new " +
            "PowerShell window and run this script again.")
    }
}

function Install-Wix {
    if (Test-Path $Wix) { return }
    Invoke-Checked "dotnet" @(
        "tool", "install", "wix",
        "--version", $WixVersion,
        "--tool-path", $WixDir
    )
}

function Invoke-Signing {
    param([string]$File)
    # signtool.exe comes with the Windows SDK.
    $Common = @(
        "sign", "/fd", "SHA256",
        "/tr", "http://timestamp.digicert.com", "/td", "SHA256"
    )
    if (Test-Path $SignCertificate) {
        if ([string]::IsNullOrEmpty($env:STRICTDOC_SIGN_PASSWORD)) {
            throw "Set STRICTDOC_SIGN_PASSWORD for a .pfx certificate."
        }
        & signtool.exe @Common /f $SignCertificate `
            /p $env:STRICTDOC_SIGN_PASSWORD $File
    }
    else {
        & signtool.exe @Common /sha1 $SignCertificate $File
    }
    if ($LASTEXITCODE -ne 0) { throw "Signing failed ($LASTEXITCODE): $File" }
}

Assert-WixPrerequisite
New-Item -ItemType Directory -Force -Path $WorkDir, $OutputDir | Out-Null

# 1. The folder of the application.
if (-not $SkipApplicationBuild) {
    & "$WindowsDir\build_installer.ps1" `
        -RepoPath $RepoPath `
        -WorkDir $WorkDir `
        -OutputDir $OutputDir `
        -Python $Python `
        -SkipInstaller
    if ($LASTEXITCODE -ne 0) {
        throw "The build of the application failed ($LASTEXITCODE)."
    }
}
if (-not (Test-Path (Join-Path $AppDir "strictdoc-desktop.exe"))) {
    throw "strictdoc-desktop.exe is missing in $AppDir"
}

# 2. The MSI package. "wix build" does not run the ICE checks of Windows
#    Installer: "wix msi validate" does, apart.
Install-Wix
$Version = Get-PackageVersion
$Package = Join-Path $OutputDir "strictdoc-desktop-$Version.msi"
Invoke-Checked $Wix @(
    "build",
    "-arch", "x64",
    "-d", "AppDir=$AppDir",
    "-d", "AppVersion=$Version",
    "-o", $Package,
    "$WindowsDir\strictdoc-desktop.wxs"
)
if (-not (Test-Path $Package)) { throw "The MSI package is missing: $Package" }

# 3. The signature (off by default: Windows only serves tests, decision D-27).
if ($SignCertificate -ne "") {
    Invoke-Signing $Package
    Write-Host "Signed: $Package"
}
else {
    Write-Host "Not signed (no -SignCertificate)."
}

$SizeMb = [math]::Round((Get-Item $Package).Length / 1MB)
Write-Host "MSI package: $Package ($SizeMb MB)"
Write-Host "Install: msiexec /i `"$Package`""
Write-Host "Uninstall: Settings, Apps, StrictDoc (or msiexec /x)"
