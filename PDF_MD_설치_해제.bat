@echo off
chcp 65001 >nul
set "MD_BAT=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$c=[IO.File]::ReadAllText($env:MD_BAT,[Text.Encoding]::UTF8); $i=$c.LastIndexOf('#PS'+'_START'); Invoke-Expression $c.Substring($i)"
echo.
pause
exit /b

#PS_START
# ===== 마르크다운 (PDF -> MD) 설치 / 해제 =====
$ErrorActionPreference = 'Stop'
$dir    = Split-Path -Parent $env:MD_BAT
$script = Join-Path $dir 'pdf_to_md.pyw'
$key    = 'HKCU:\Software\Classes\SystemFileAssociations\.pdf\shell\ConvertToMD'
$proto  = 'HKCU:\Software\Classes\mdconv'     # 엣지/크롬 확장이 부르는 주소 (mdconv:PDF주소)

function Install-MD {
    if (-not (Test-Path $script)) { throw "pdf_to_md.pyw 를 찾을 수 없습니다: $script" }
    function Find-PythonW {
        # 1) PATH의 python (Microsoft Store 가짜 실행파일은 제외)
        foreach ($n in 'pythonw.exe', 'python.exe') {
            foreach ($c in (Get-Command $n -All -ErrorAction SilentlyContinue)) {
                if ($c.Source -notmatch 'WindowsApps') {
                    $w = Join-Path (Split-Path $c.Source) 'pythonw.exe'
                    if (Test-Path $w) { return $w }
                }
            }
        }
        # 2) py 런처
        if (Get-Command py -ErrorAction SilentlyContinue) {
            try {
                $exe = (& py -3 -c "import sys;print(sys.executable)") 2>$null
                if ($exe) { $w = Join-Path (Split-Path $exe) 'pythonw.exe'; if (Test-Path $w) { return $w } }
            } catch {}
        }
        # 3) 기본 설치 위치
        $cands = @()
        $cands += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\pythonw.exe" -ErrorAction SilentlyContinue
        $cands += Get-ChildItem "$env:ProgramFiles\Python3*\pythonw.exe" -ErrorAction SilentlyContinue
        if ($cands) { return ($cands | Sort-Object FullName -Descending | Select-Object -First 1).FullName }
        return $null
    }

    Write-Host "1/3 파이썬 확인 중..."
    $pyw = Find-PythonW
    if (-not $pyw) {
        Write-Host "   파이썬이 없어 설치합니다 (winget, 몇 분 걸릴 수 있음)..."
        winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
        $pyw = Find-PythonW
        if (-not $pyw) { throw "파이썬 설치를 확인하지 못했습니다. 창을 닫고 이 파일을 한 번 더 실행해 주세요." }
    }
    $py = Join-Path (Split-Path $pyw) 'python.exe'
    Write-Host "   사용: $py"

    Write-Host "2/3 변환 모듈(pymupdf4llm) 설치 중..."
    & $py -m pip install --upgrade --quiet --user pymupdf4llm
    if ($LASTEXITCODE -ne 0) { & $py -m pip install --upgrade --quiet pymupdf4llm }
    # 우클릭 메뉴가 쓰는 같은 파이썬에서 모듈을 불러올 수 있는지 확인
    & $py -c "import pymupdf4llm"
    if ($LASTEXITCODE -ne 0) { throw "pymupdf4llm 설치를 확인하지 못했습니다." }

    Write-Host "3/3 우클릭 메뉴 · 브라우저 연결 등록 중..."
    New-Item -Path $key -Force | Out-Null
    Set-ItemProperty -Path $key -Name '(default)' -Value '마르크다운'
    Set-ItemProperty -Path $key -Name 'Icon' -Value "`"$pyw`",0"
    Set-ItemProperty -Path $key -Name 'MultiSelectModel' -Value 'Document'
    New-Item -Path "$key\command" -Force | Out-Null
    Set-ItemProperty -Path "$key\command" -Name '(default)' -Value "`"$pyw`" `"$script`" `"%1`""
    # 브라우저 확장용 주소(mdconv:) 등록
    New-Item -Path $proto -Force | Out-Null
    Set-ItemProperty -Path $proto -Name '(default)' -Value 'URL:마르크다운'
    Set-ItemProperty -Path $proto -Name 'URL Protocol' -Value ''
    New-Item -Path "$proto\DefaultIcon" -Force | Out-Null
    Set-ItemProperty -Path "$proto\DefaultIcon" -Name '(default)' -Value "`"$pyw`",0"
    New-Item -Path "$proto\shell\open\command" -Force | Out-Null
    Set-ItemProperty -Path "$proto\shell\open\command" -Name '(default)' -Value "`"$pyw`" `"$script`" `"%1`""

    Write-Host ""
    Write-Host "완료! PDF 파일을 오른쪽 클릭 → '마르크다운' 을 누르세요."
    Write-Host "(Windows 11은 '더 많은 옵션 표시' 또는 Shift+오른쪽 클릭 메뉴에 나옵니다)"
    Write-Host "엣지/크롬에서 쓰려면 '브라우저확장' 폴더를 확장 프로그램으로 한 번 추가하세요. (설명서 참고)"

}

function Uninstall-MD {
    if (Test-Path $key) { Remove-Item -Path $key -Recurse -Force; Write-Host "우클릭 메뉴 '마르크다운' 을 해제했습니다." }
    else { Write-Host "등록된 메뉴가 없습니다." }
    if (Test-Path $proto) { Remove-Item -Path $proto -Recurse -Force; Write-Host "브라우저 연결(mdconv:)을 해제했습니다." }
    Write-Host "엣지/크롬의 확장 프로그램은 각 브라우저의 확장 관리 화면에서 '제거' 를 눌러 지워 주세요."
}

Write-Host "=============================================="
Write-Host "  마르크다운 (PDF -> MD 변환)"
Write-Host "=============================================="
Write-Host "  1. 설치 (우클릭 메뉴 + 브라우저 연결 등록 / 다시 등록)"
Write-Host "  2. 해제 (우클릭 메뉴 + 브라우저 연결 제거)"
Write-Host ""
$ans = Read-Host "번호를 입력하고 Enter 를 누르세요 (1 또는 2)"
Write-Host ""
try {
    switch ($ans.Trim()) {
        '1' { Install-MD }
        '2' { Uninstall-MD }
        default { Write-Host "1 또는 2 를 입력해 주세요. 창을 닫고 다시 실행하면 됩니다." }
    }
} catch {
    Write-Host ""
    Write-Host "오류: $($_.Exception.Message)" -ForegroundColor Red
}
