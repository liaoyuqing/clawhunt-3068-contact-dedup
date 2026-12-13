$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'; $env:PYTHONPATH=''
New-Item -ItemType Directory -Force -Path docs\checks | Out-Null
Remove-Item -Force docs\checks\*.log -ErrorAction SilentlyContinue

$s = @'
python -m compileall -q contact_dedup tests tools
'@
Invoke-Expression $s *> docs\checks\compile.log
$compileExit = $LASTEXITCODE

python -m contact_dedup.cli --out docs\checks\actual_answers.txt *>&1 | Tee-Object -FilePath docs\checks\cli.log | Out-Null
$cliExit = $LASTEXITCODE

"--- command: python -m pytest -q -p no:randomly" | Out-File -Encoding utf8 -Append docs\checks\pytest.log
python -m pytest -q -p no:randomly *>&1 | Tee-Object -Variable pytestOut | Out-File -Encoding utf8 -Append docs\checks\pytest.log
$pytestExit = $LASTEXITCODE

"--- command: python -m pytest -q tests\test_acceptance.py -v -p no:randomly" | Out-File -Encoding utf8 -Append docs\checks\pytest_acceptance.log
python -m pytest -q -v -p no:randomly tests\test_acceptance.py *>&1 | Out-File -Encoding utf8 -Append docs\checks\pytest_acceptance.log
$accExit = $LASTEXITCODE

"--- command: python -m pytest -q -v -p no:randomly tests\test_scenarios.py" | Out-File -Encoding utf8 -Append docs\checks\pytest_scenarios.log
python -m pytest -q -v -p no:randomly tests\test_scenarios.py *>&1 | Out-File -Encoding utf8 -Append docs\checks\pytest_scenarios.log
$scenExit = $LASTEXITCODE

"--- command: python tools\compare_answers.py --expected tests\cases\expected_answers.txt --actual docs\checks\actual_answers.txt" | Out-File -Encoding utf8 -Append docs\checks\compare.log
python tools\compare_answers.py *>&1 | Out-File -Encoding utf8 -Append docs\checks\compare.log
$cmpExit = $LASTEXITCODE

python tools\ac_evidence.py *>&1 | Out-File -Encoding utf8 -Append docs\checks\evidence.log
$evExit = $LASTEXITCODE

Write-Output "compile_exit=$compileExit"
Write-Output "cli_exit=$cliExit"
Write-Output "pytest_exit=$pytestExit"
Write-Output "acceptance_exit=$accExit"
Write-Output "scenarios_exit=$scenExit"
Write-Output "compare_exit=$cmpExit"
Write-Output "evidence_exit=$evExit"
Write-Output "--- pytest tail"
Get-Content docs\checks\pytest.log -Tail 3
Write-Output "--- compare"
Get-Content docs\checks\compare.log
Write-Output "--- counts"
$t = [System.IO.File]::ReadAllLines("$PWD\docs\checks\actual_answers.txt") | Where-Object { $_.Trim() -ne '' }
Write-Output "actual_lines=$($t.Count)"
Write-Output "group_lines=$(($t | Select-String '^GROUP').Count)"
Write-Output "issue_lines=$(($t | Select-String '^ISSUE').Count)"
Write-Output "cluster_lines=$(($t | Select-String '^CLUSTER').Count)"