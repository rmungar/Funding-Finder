<#
.SYNOPSIS
    Copy the Space files, commit them and push to the Hugging Face Space.

.DESCRIPTION
    The Space clone lives next to this project (..\hf-space) by default.
    The Hugging Face write token is read from the HF_TOKEN environment
    variable, from HF_TOKEN=... in the project .env file, or from the token
    stored by "hf auth login".

.EXAMPLE
    .\scripts\sync_space.ps1 -Message "Update search UI"
#>
param(
    [string]$Message = "Sync Space files",
    [string]$SpaceDir = ""
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
if (-not $SpaceDir) {
    $SpaceDir = Join-Path (Split-Path -Parent $root) "hf-space"
}

$repo = "carlosfr05/Funding_Finder"
$branch = "main"
# Only shared application files are copied.  common.py lives only in the
# Space, and the Space requirements.txt is intentionally different.
$files = @(
    "app.py", "catalog.py", "i18n.py", "pipeline.py", "profile.py", "rag.py",
    "ui\__init__.py", "ui\styles.py", "ui\results.py"
)

function Get-HfToken {
    foreach ($name in @("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")) {
        $value = [Environment]::GetEnvironmentVariable($name)
        if ($value) {
            return $value.Trim()
        }
    }
    $envFile = Join-Path $root ".env"
    if (Test-Path $envFile) {
        $line = Get-Content $envFile |
            Where-Object { $_ -match '^\s*HF_TOKEN\s*=' } |
            Select-Object -First 1
        if ($line) {
            return (($line -split '=', 2)[1]).Trim().Trim('"').Trim("'")
        }
    }
    # Token stored by "hf auth login".
    $tokenFile = Join-Path $HOME ".cache\huggingface\token"
    if (Test-Path $tokenFile) {
        return (Get-Content $tokenFile -Raw).Trim()
    }
    return ""
}

$token = Get-HfToken
if (-not $token) {
    throw "Run 'hf auth login' once, or add HF_TOKEN=hf_... to .env."
}

if (-not (Test-Path (Join-Path $SpaceDir ".git"))) {
    git clone "https://huggingface.co/spaces/$repo" $SpaceDir
    if ($LASTEXITCODE -ne 0) {
        throw "git clone failed."
    }
}

foreach ($file in $files) {
    $sourceFile = Join-Path $root $file
    $destination = Join-Path $SpaceDir $file
    $destinationDirectory = Split-Path -Parent $destination
    if (-not (Test-Path $destinationDirectory)) {
        New-Item -ItemType Directory -Path $destinationDirectory -Force | Out-Null
    }
    Copy-Item $sourceFile $destination -Force
}

$gitFiles = $files | ForEach-Object { $_ -replace '\\', '/' }

# The Space requirements is maintained by hand, but PDF uploads need pypdf and
# it is easy to forget: add it to the clone when missing.
$spaceRequirements = Join-Path $SpaceDir "requirements.txt"
if ((Test-Path $spaceRequirements) -and
    -not (Select-String -Path $spaceRequirements -Pattern '^\s*pypdf' -Quiet)) {
    Add-Content $spaceRequirements "pypdf>=5,<7"
}
if (Test-Path $spaceRequirements) {
    $gitFiles += "requirements.txt"
}

git -C $SpaceDir add -- $gitFiles
if ($LASTEXITCODE -ne 0) {
    throw "git add failed."
}

# Exit code 1 means there are staged changes; 0 means nothing new.
git -C $SpaceDir diff --cached --quiet
if ($LASTEXITCODE -gt 1) {
    throw "git diff failed."
}
if ($LASTEXITCODE -eq 1) {
    git -C $SpaceDir -c user.name="carlosfr05" `
        -c user.email="carlosfr05@users.noreply.huggingface.co" `
        commit -m $Message
    if ($LASTEXITCODE -ne 0) {
        throw "git commit failed."
    }
}

$pending = git -C $SpaceDir rev-list --count "origin/$branch..HEAD"
if ($LASTEXITCODE -ne 0) {
    throw "Could not compare the Space clone with origin/$branch."
}
if ($pending.Trim() -eq "0") {
    Write-Output "No changes to push."
    exit 0
}

# A temporary credential file keeps the token out of the remote URL and out of
# the clone's permanent git configuration.  Git config treats backslashes as
# escapes, so the Windows path uses forward slashes.  Disable terminal prompts,
# askpass helpers and existing credential managers so a bad token fails fast
# instead of waiting for input (VS Code exports GIT_ASKPASS in some terminals).
$env:GIT_TERMINAL_PROMPT = "0"
$env:GIT_ASKPASS = ""
$env:SSH_ASKPASS = ""
$credentials = ((Join-Path $env:TEMP "hf-space-credentials") -replace '\\', '/')
"https://carlosfr05:$token@huggingface.co/spaces/$repo" |
    Set-Content -Path $credentials -Encoding ASCII
try {
    git -C $SpaceDir -c credential.helper= `
        -c "credential.helper=store --file=$credentials" push origin $branch
    if ($LASTEXITCODE -ne 0) {
        throw "git push failed."
    }
}
finally {
    Remove-Item $credentials -Force -ErrorAction SilentlyContinue
}

Write-Output "Push complete. Hugging Face is rebuilding the Space."
