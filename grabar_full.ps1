param([string]$Url='http://127.0.0.1:8083',[switch]$SkipTests,[switch]$Login)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8='1'
$env:PYTHONIOENCODING='utf-8'
$env:Path=[Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User')+';'+$env:Path
$python='.venv-web-win\Scripts\python.exe'
if (!(Test-Path $python)) {
  $base=Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
  if (!(Test-Path $base)) { $base=(Get-Command python.exe -ErrorAction Stop).Source }
  & $base -m venv .venv-web-win
  if ($LASTEXITCODE) { throw 'Virtual environment creation failed' }
}
& $python -c 'import playwright, pyautogui'
if ($LASTEXITCODE) { throw 'Local dependencies missing. This launcher does not download packages.' }
$opts=@('--url',$Url)
if ($SkipTests) { $opts += '--skip-tests' }
& $python scripts\grabar_full_en.py @opts
if ($LASTEXITCODE) { throw 'Demo failed. See evidencias/demo_full_en/run.log' }
Start-Process explorer.exe (Join-Path $PSScriptRoot 'evidencias\demo_full_en')
