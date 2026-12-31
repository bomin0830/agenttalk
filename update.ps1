# AgentTalk 업데이트(Windows): 설치 폴더의 VERSION 과 GitHub 최신 Release 를 비교해 새 버전이면 묶음(agenttalk.zip)을 받아 코드만 바꾼다.
# 그대로 두는 것: config.json, 데이터(docs\ 의 방 대화·문서, state\, handoffs\, models\, python\, 로그), 고친 rules\*.md(새 판은 .new 로 옆에 둠)
# 서버가 켜져 있었으면 껐다가 다시 켠다. 사용: 시작 메뉴 「AgentTalk 업데이트」 또는 powershell -ExecutionPolicy Bypass -File update.ps1
# 시험용 환경변수: AGENTTALK_UPDATE_API(최신 Release JSON 주소), AGENTTALK_URL(묶음 주소)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$env:PYTHONIOENCODING = 'utf-8'  # python 출력(「멈춤」 등)을 UTF-8 로 받기
$Repo = 'bomin0830/agenttalk'
$Dir = $PSScriptRoot
$Api = if ($env:AGENTTALK_UPDATE_API) { $env:AGENTTALK_UPDATE_API } else { "https://api.github.com/repos/$Repo/releases/latest" }
$Url = if ($env:AGENTTALK_URL) { $env:AGENTTALK_URL } else { "https://github.com/$Repo/releases/latest/download/agenttalk.zip" }
$Py = Join-Path $Dir 'python\python.exe'
if (-not (Test-Path $Py)) { $Py = 'python' }
function Finish($m) { Write-Host $m; if ($Host.Name -eq 'ConsoleHost' -and -not $env:AGENTTALK_NOPAUSE) { Read-Host '엔터를 누르면 닫힙니다' | Out-Null }; exit }

$cur = (Get-Content (Join-Path $Dir 'VERSION') -ErrorAction SilentlyContinue) -as [string]
if (-not $cur) { $cur = '0.0.0' }
try { $latest = ((Invoke-RestMethod $Api -Headers @{ Accept = 'application/vnd.github+json' }).tag_name).TrimStart('v') }
catch { Finish 'X 최신 버전을 확인하지 못했습니다(인터넷 연결 또는 아직 Release 없음).' }
if (-not ([version]$latest -gt [version]$cur.Trim())) { Finish "이미 최신입니다 (v$cur)" }

Write-Host "==> v$cur → v$latest 받는 중"
$tmp = Join-Path $env:TEMP ('agenttalk-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
  $zip = Join-Path $tmp 'agenttalk.zip'
  Invoke-WebRequest $Url -OutFile $zip -UseBasicParsing
  Expand-Archive $zip -DestinationPath (Join-Path $tmp 'x')
  $new = Join-Path $tmp 'x\agenttalk'
  if (-not ((Test-Path (Join-Path $new 'at.py')) -and (Test-Path (Join-Path $new 'VERSION')))) { Finish "X 묶음이 올바르지 않습니다: $Url" }
  Remove-Item (Join-Path $new 'config.json') -ErrorAction SilentlyContinue  # 사용자 설정을 덮지 않게
  # 사용자가 고친 규칙 파일은 남기고 새 판은 .new 로
  Get-ChildItem (Join-Path $new 'rules\*.md') -ErrorAction SilentlyContinue | ForEach-Object {
    $mine = Join-Path $Dir ('rules\' + $_.Name)
    if ((Test-Path $mine) -and ((Get-FileHash $mine).Hash -ne (Get-FileHash $_.FullName).Hash)) {
      Move-Item $_.FullName "$mine.new" -Force
      Write-Host "규칙 파일은 그대로 둠: $mine (새 판: $mine.new — 비교해서 필요하면 옮기세요)"
    }
  }
  $out = & $Py (Join-Path $Dir 'ctl.py') stop 2>&1 | Out-String
  $wasRunning = $out -match '멈춤'
  Copy-Item (Join-Path $new '*') $Dir -Recurse -Force  # 묶음 안의 파일만 덮어씀(그 밖의 파일·폴더는 손대지 않음)
  Write-Host "바꿈: v$(Get-Content (Join-Path $Dir 'VERSION')) ($Dir)"
  if ($wasRunning) { & $Py (Join-Path $Dir 'ctl.py') start }
} finally { Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }
Finish '켜져 있던 에이전트는 다음 명령부터 새 코드를 씁니다. 점검: 시작 메뉴 「AgentTalk」를 열고 master 방 확인'
