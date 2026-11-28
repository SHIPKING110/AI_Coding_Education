# Question bank parser fix deployment script
# Section headers' "shared N questions" are no longer treated as total document count
# Usage: run regression tests -> rebuild backend container -> commit & push
Set-Location $PSScriptRoot

Write-Host "[1/4] Running question bank regression tests..." -ForegroundColor Cyan
Push-Location backend
.\.venv\Scripts\python.exe -m pytest tests/test_question_bank.py -q
Pop-Location

Write-Host "[2/4] Rebuilding backend container..." -ForegroundColor Cyan
docker compose up -d --build backend

Write-Host "[3/4] Committing changes..." -ForegroundColor Cyan
git add backend/app/services/question_bank_parser.py backend/tests/test_question_bank.py
git commit -m "Fix question bank parser: section header 'shared N questions' is not treated as total document count"

Write-Host "[4/4] Pushing to remote..." -ForegroundColor Cyan
git push origin main

Write-Host "Done." -ForegroundColor Green
