# AgentTalk 한 줄 설치(Windows, 관리자 권한 필요 없음). PowerShell 에 붙여 넣기:
#   irm https://raw.githubusercontent.com/bomin0830/agenttalk/main/install.ps1 | iex
# 하는 일: Python(이 사용자 전용)·Git(있으면 건너뜀)·Claude Code 설치 → 최신 Release 묶음(agenttalk.zip) 받아 풀기
#   → config.json(없을 때만) → 시작 메뉴 바로가기·로그인 때 자동 시작 → 서버 켜고 브라우저 열기 → 점검(doctor)
# 바꿀 수 있는 값(환경변수): AGENTTALK_DIR(설치 폴더, 기본 %LOCALAPPDATA%\AgentTalk), AGENTTALK_WORK(작업 폴더, 기본 %USERPROFILE%\agenttalk-work),
#   AGENTTALK_PORT(기본 4900, 쓰는 중이면 4910·4920… 중 빈 번호), AGENTTALK_URL(묶음 주소, 시험용), AGENTTALK_DRYRUN=1(확인만, 아무것도 안 바꿈),
#   AGENTTALK_YES=1(Claude Code 설치를 묻지 않고 진행)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # 내려받기 진행 막대가 PowerShell 5 에서 매우 느림
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$env:PYTHONIOENCODING = 'utf-8'
$Repo = 'bomin0830/agenttalk'
$PyVer = '3.12.8'
$Dir = if ($env:AGENTTALK_DIR) { $env:AGENTTALK_DIR } else { Join-Path $env:LOCALAPPDATA 'AgentTalk' }
$Work = if ($env:AGENTTALK_WORK) { $env:AGENTTALK_WORK } else { Join-Path $env:USERPROFILE 'agenttalk-work' }
$Url = if ($env:AGENTTALK_URL) { $env:AGENTTALK_URL } else { "https://github.com/$Repo/releases/latest/download/agenttalk.zip" }
$Dry = $env:AGENTTALK_DRYRUN -eq '1'
$PyDir = Join-Path $Dir 'python'

function Say($m) { Write-Host ''; Write-Host "==> $m" -ForegroundColor Cyan }
function Die($m) { Write-Host ''; Write-Host "X $m" -ForegroundColor Red; throw $m }
function Do-Step($what, [scriptblock]$act) { if ($Dry) { Write-Host "  (시험) $what" } else { & $act } }
function Add-UserPath($p) {
  # 사용자 PATH 맨 앞에 더한다(관리자 권한 필요 없음). 지금 창에도 바로 적용
  $cur = [Environment]::GetEnvironmentVariable('Path', 'User')
  $parts = @($cur -split ';' | Where-Object { $_ -and ($_.TrimEnd('\') -ne $p.TrimEnd('\')) })
  [Environment]::SetEnvironmentVariable('Path', (@($p) + $parts) -join ';', 'User')
  $env:Path = "$p;$env:Path"
}
function Write-Utf8($path, $text) { [IO.File]::WriteAllText($path, $text, (New-Object Text.UTF8Encoding $false)) }  # BOM 없이(python json 이 읽게)
function Port-Free($p) {
  try { $l = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback, $p); $l.Start(); $l.Stop(); return $true } catch { return $false }
}
function Make-Shortcut($lnk, $target, $arguments, $desc) {
  $s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
  $s.TargetPath = $target; $s.Arguments = $arguments; $s.WorkingDirectory = $Dir; $s.Description = $desc
  $s.Save()
}

if (Test-Path (Join-Path $Dir 'at.py')) {
  $v = Get-Content (Join-Path $Dir 'VERSION') -ErrorAction SilentlyContinue
  Write-Host "이미 설치돼 있습니다: $Dir (v$v)"
  Write-Host "새 버전으로 바꾸려면: 시작 메뉴 「AgentTalk 업데이트」 또는 powershell -ExecutionPolicy Bypass -File `"$Dir\update.ps1`""
  return
}
if ((Test-Path $Dir) -and (Get-ChildItem $Dir -Force | Where-Object { $_.Name -ne 'python' })) {
  Die "$Dir 폴더가 비어 있지 않습니다. 다른 곳에 깔려면 `$env:AGENTTALK_DIR='<폴더>' 를 먼저 실행한 뒤 다시 실행하세요."
}

# 1. Python(이 사용자 전용, AgentTalk 폴더 안). 이미 깔린 것이 있어도 섞이지 않게 따로 둔다
$Py = Join-Path $PyDir 'python.exe'
if (-not (Test-Path $Py)) {
  $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'amd64' }
  $pyUrl = "https://www.python.org/ftp/python/$PyVer/python-$PyVer-$arch.exe"
  Say "Python $PyVer 설치(이 사용자 전용, 관리자 권한 없음): $PyDir"
  Do-Step "받기 $pyUrl → 조용히 설치" {
    $exe = Join-Path $env:TEMP "agenttalk-python-$PyVer.exe"
    Invoke-WebRequest $pyUrl -OutFile $exe -UseBasicParsing
    $p = Start-Process $exe -ArgumentList @('/quiet', 'InstallAllUsers=0', "TargetDir=`"$PyDir`"", 'PrependPath=0', 'Include_launcher=0',
      'Include_test=0', 'Include_doc=0', 'Include_tcltk=0', 'Shortcuts=0', 'AssociateFiles=0') -Wait -PassThru
    Remove-Item $exe -ErrorAction SilentlyContinue
    if ($p.ExitCode -ne 0 -or -not (Test-Path $Py)) { Die "Python 설치 실패(코드 $($p.ExitCode)). 인터넷 연결을 확인하고 다시 실행하세요." }
  }
}
# 에이전트에게 주는 명령은 「python3 …」이므로 같은 폴더에 python3.exe 를 둔다(Microsoft Store 가짜 python3 보다 앞에 오게 PATH 맨 앞)
Do-Step "python3.exe 만들기·사용자 PATH 에 $PyDir 더하기" {
  Copy-Item $Py (Join-Path $PyDir 'python3.exe') -Force
  Add-UserPath $PyDir
}

# 2. Git for Windows(권장: Claude Code 의 Bash 도구가 씀. 없으면 Claude Code 가 PowerShell 을 씀)
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    Say 'Git for Windows 설치(권장, 이 사용자 전용)'
    Do-Step 'winget install Git.Git --scope user' {
      winget install --id Git.Git -e --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Host
      if ($LASTEXITCODE -ne 0) { Write-Host '  Git 설치를 건너뜁니다(없어도 동작합니다. 나중에 https://git-scm.com 에서 설치 가능).' }
    }
  } else {
    Write-Host '참고: Git for Windows 가 없습니다(없어도 동작합니다. 있으면 더 안정적: https://git-scm.com).'
  }
}

# 3. Claude Code(공식 설치 방법: irm https://claude.ai/install.ps1 | iex, 관리자 권한 필요 없음)
$ClaudeBin = Join-Path $env:USERPROFILE '.local\bin'
$NoClaude = $false
if (-not (Get-Command claude -ErrorAction SilentlyContinue) -and -not (Test-Path (Join-Path $ClaudeBin 'claude.exe'))) {
  Say 'Claude Code 가 없습니다'
  Write-Host 'AgentTalk 는 Windows 에서 Claude Code 에이전트를 씁니다(창 없이). Codex 는 터미널 화면(tmux) 방식에서만 뜨므로 Windows 에서는 WSL2 가 필요합니다(맨 끝 안내).'
  if (Get-Command codex -ErrorAction SilentlyContinue) { Write-Host '참고: Codex 가 깔려 있지만 Windows 에서 바로 쓸 수는 없습니다. Codex 를 쓰려면 Claude Code 설치를 건너뛰고 맨 끝 WSL2 안내를 따르세요.' }
  $ans = if ($Dry -or $env:AGENTTALK_YES -eq '1') { 'y' } else { Read-Host 'Claude Code 를 지금 설치할까요? [Y/n]' }
  if ($ans -match '^(|y|yes|예|네)$') {
    Do-Step 'irm https://claude.ai/install.ps1 | iex (새 PowerShell 에서)' {
      powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://claude.ai/install.ps1 | iex' | Out-Host
    }
  } else {
    $NoClaude = $true
    Write-Host 'Claude Code 설치를 건너뜁니다. 나중에 설치하려면: irm https://claude.ai/install.ps1 | iex'
  }
}
if (Test-Path (Join-Path $ClaudeBin 'claude.exe')) { Do-Step "사용자 PATH 에 $ClaudeBin 더하기" { Add-UserPath $ClaudeBin } }

# 4. 최신 Release 묶음 받기
Say 'AgentTalk 받는 중'
Do-Step "받기 $Url → $Dir" {
  $tmp = Join-Path $env:TEMP ('agenttalk-' + [guid]::NewGuid().ToString('N'))
  New-Item -ItemType Directory -Path $tmp | Out-Null
  try {
    $zip = Join-Path $tmp 'agenttalk.zip'
    try { Invoke-WebRequest $Url -OutFile $zip -UseBasicParsing } catch { Die "받기 실패: $Url (인터넷 연결이나 Release 가 있는지 확인)" }
    Expand-Archive $zip -DestinationPath (Join-Path $tmp 'x')
    $src = Join-Path $tmp 'x\agenttalk'
    if (-not (Test-Path (Join-Path $src 'at.py'))) { Die "묶음 안에 agenttalk\at.py 가 없습니다: $Url" }
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    Copy-Item (Join-Path $src '*') $Dir -Recurse -Force
  } finally { Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }
  Write-Host "설치 폴더: $Dir (v$(Get-Content (Join-Path $Dir 'VERSION')))"
}

# 5. 설정 파일(있으면 그대로 둠). 에이전트는 창 없이 Claude Code 로 뜬다(runner: stream)
$Cfg = Join-Path $Dir 'config.json'
$Port = if ($env:AGENTTALK_PORT) { [int]$env:AGENTTALK_PORT } else { 4900 }
if (-not (Test-Path $Cfg)) {
  while (-not (Port-Free $Port)) { $Port += 10 }
  $w = $Work -replace '\\', '/'
  $json = @"
{
  "port": $Port,
  "orca": {"enabled": false},
  "runner": "stream",
  "workspaces_dir": "$w",
  "fixed_rooms": {
    "_master": {"title": "master", "owner": "master", "worktree": "$w/master"}
  }
}
"@
  Do-Step "config.json 만들기(포트 $Port)" { Write-Utf8 $Cfg $json; Write-Host "설정 파일 만듦: $Cfg (포트 $Port)" }
} else {
  Write-Host "설정 파일 그대로 둠: $Cfg"
  $Port = & $Py -c "import json,sys; print(json.load(open(sys.argv[1], encoding='utf-8')).get('port', 4900))" $Cfg
}

# 6. 시작 메뉴 바로가기(켜기·끄기·업데이트)와 로그인 때 자동 시작
$Pyw = Join-Path $PyDir 'pythonw.exe'
$Menu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
$Startup = Join-Path $Menu 'Startup'
Say '시작 메뉴 바로가기·로그인 때 자동 시작'
Do-Step "바로가기 만들기: $Menu\AgentTalk.lnk 등" {
  Make-Shortcut (Join-Path $Menu 'AgentTalk.lnk') $Pyw "`"$Dir\ctl.py`" start --open" 'AgentTalk 켜고 브라우저로 열기'
  Make-Shortcut (Join-Path $Menu 'AgentTalk 끄기.lnk') $Pyw "`"$Dir\ctl.py`" stop" 'AgentTalk 서버 끄기'
  Make-Shortcut (Join-Path $Menu 'AgentTalk 업데이트.lnk') 'powershell.exe' "-NoProfile -ExecutionPolicy Bypass -File `"$Dir\update.ps1`"" 'AgentTalk 새 버전 받기'
  Make-Shortcut (Join-Path $Startup 'AgentTalk.lnk') $Pyw "`"$Dir\ctl.py`" start" '로그인하면 AgentTalk 서버 켜기'
}

# 7. 서버 켜기·브라우저 열기 → 점검
Say '서버 켜기'
Do-Step "$Py ctl.py start --open" { & $Py (Join-Path $Dir 'ctl.py') start --open }
Say '점검(doctor)'
Do-Step "$Py at.py doctor" { & $Py (Join-Path $Dir 'at.py') doctor }

Write-Host @"

==> 설치 끝. 사람이 해야 할 것:
  1. Claude 로그인(처음 한 번): 새 PowerShell 창을 열고 claude 를 입력해 안내대로 로그인하세요.
     Claude 구독(Pro·Max 등) 또는 Anthropic Console 계정이 필요합니다. 이 단계는 설치 스크립트가 대신할 수 없습니다.
  2. 브라우저에서 http://localhost:$Port 를 열고 master 방의 [감시 켜기]를 누르면 master(총괄 비서)가 켜집니다.
     에이전트가 허락을 물으면 방에 [허용]/[거절] 카드가 뜹니다.
  3. 다음부터는 시작 메뉴 「AgentTalk」로 엽니다(로그인하면 서버는 자동으로 켜짐). 새 버전: 시작 메뉴 「AgentTalk 업데이트」.
  음성 입력은 Windows 에서 쓸 수 없습니다(맥 전용).

$(if ($NoClaude) { "※ Claude Code 를 설치하지 않아 지금은 에이전트를 띄울 수 없습니다. Claude Code 를 설치하거나, 다른 에이전트 CLI 를 쓰려면 아래 WSL2 를 따르세요.`n" })
선택: 전체 기능(다른 에이전트 CLI·터미널 화면)이 필요하면 WSL2 — 지금 되는 다른 CLI 는 Codex 입니다
  1) 관리자 PowerShell 에서: wsl --install   (다시 시작 후 Ubuntu 사용자 이름·비밀번호를 정함)
  2) Ubuntu 창에서: sudo apt-get update && sudo apt-get install -y tmux python3 curl nodejs npm
  3) Ubuntu 창에서 Codex 설치·로그인: sudo npm install -g @openai/codex && codex login
  4) Ubuntu 창에서: curl -fsSL https://raw.githubusercontent.com/$Repo/main/install.sh | AGENTTALK_RUNNER=tmux bash
     (Ubuntu 에 Claude Code 가 없으면 Codex 로 뜹니다. 둘 다 있으면 config.json 에 "agent_cli": "codex")
  (WSL2 는 자동으로 설치하지 않습니다. 위 Windows 설치와 따로 돌아가므로 하나만 쓰세요.)
"@
