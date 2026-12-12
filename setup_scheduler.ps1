param(
    [string]$DailyTime = "08:00"
)

$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $ProjectDir ".venv\Scripts\python.exe"
$PythonwExe = Join-Path $ProjectDir ".venv\Scripts\pythonw.exe"
$MainScript = Join-Path $ProjectDir "main.py"

if (-not (Test-Path $PythonExe)) {
    Write-Error "Virtual environment not found at $PythonExe. Run setup first."
}

# 1. Daily task: fetch yesterday's games, analyze with Stockfish, and email digest
$FetchAction = New-ScheduledTaskAction `
    -Execute $PythonExe `
    -Argument "`"$MainScript`" run" `
    -WorkingDirectory $ProjectDir

$FetchTrigger = New-ScheduledTaskTrigger -Daily -At $DailyTime

Register-ScheduledTask `
    -TaskName "ChessPuzzleTrainer-DailyFetch" `
    -Action $FetchAction `
    -Trigger $FetchTrigger `
    -Description "Fetch yesterday's Chess.com games, generate blunder/miss/mistake puzzles, and email digest." `
    -Force | Out-Null

# 2. Logon task: keep the local interactive puzzle trainer web server running in the background
$ServeExe = if (Test-Path $PythonwExe) { $PythonwExe } else { $PythonExe }
$ServeAction = New-ScheduledTaskAction `
    -Execute $ServeExe `
    -Argument "`"$MainScript`" serve" `
    -WorkingDirectory $ProjectDir

$ServeTrigger = New-ScheduledTaskTrigger -AtLogOn

Register-ScheduledTask `
    -TaskName "ChessPuzzleTrainer-WebServer" `
    -Action $ServeAction `
    -Trigger $ServeTrigger `
    -Description "Run the local Chess Puzzle Trainer web server for solving emailed puzzles." `
    -Force | Out-Null

Write-Host "Scheduled tasks registered:"
Write-Host "  1. ChessPuzzleTrainer-DailyFetch (runs daily at $DailyTime)"
Write-Host "  2. ChessPuzzleTrainer-WebServer (runs at logon so email links open immediately)"
Write-Host ""
Write-Host "To start the web server right now without logging out, run:"
Write-Host "  Start-ScheduledTask -TaskName 'ChessPuzzleTrainer-WebServer'"
