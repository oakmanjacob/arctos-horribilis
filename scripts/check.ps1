param(
    [switch]$Docker,
    [switch]$NoCache
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Push-Location $RepoRoot

try {
    if ($Docker) {
        if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
            Write-Error "Docker is not installed or not on PATH."
            exit 1
        }

        $imageName = "arctos-horribilis-ci"
        $buildArgs = @("build", "-f", "Dockerfile.ci", "-t", $imageName)
        if ($NoCache) {
            $buildArgs += "--no-cache"
        }
        $buildArgs += "."

        Write-Host "==> Building clean CI container ($imageName)..." -ForegroundColor Cyan
        & docker @buildArgs
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }

        Write-Host "==> Running CI checks inside Docker container..." -ForegroundColor Cyan
        & docker run --rm $imageName
        exit $LASTEXITCODE
    }

    # Fast local checks (uses .venv when present)
    $venvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
    $venvPytest = Join-Path $RepoRoot ".venv\Scripts\pytest.exe"
    $venvRuff = Join-Path $RepoRoot ".venv\Scripts\ruff.exe"
    $python = if (Test-Path $venvPython) { $venvPython } else { "python" }

    if ((Test-Path "pyproject.toml") -and (Test-Path $venvRuff)) {
        Write-Host "==> Running ruff check..." -ForegroundColor Cyan
        $lintTargets = @("src", "tests", "app") | Where-Object { Test-Path $_ }
        & $venvRuff check @lintTargets
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }
    }

    if ((Test-Path "pyproject.toml") -and (Test-Path $venvPytest)) {
        Write-Host "==> Running pytest..." -ForegroundColor Cyan
        & $venvPytest -v
        exit $LASTEXITCODE
    }

    Write-Host "==> Running unittest discovery..." -ForegroundColor Cyan
    & $python -m unittest discover -v
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
