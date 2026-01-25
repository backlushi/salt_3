# Добавление правила Windows Firewall для uvicorn на порту 8000
# ЗАПУСКАТЬ ОТ ИМЕНИ АДМИНИСТРАТОРА!

Write-Host "=== Добавление правила Windows Firewall ===" -ForegroundColor Cyan

# Проверка прав администратора
$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Host "ОШИБКА: Запустите PowerShell от имени Администратора!" -ForegroundColor Red
    exit 1
}

# Удалить старое правило если есть
Write-Host "`nУдаление старых правил..." -ForegroundColor Yellow
Remove-NetFirewallRule -DisplayName "FastAPI Uvicorn (Python)" -ErrorAction SilentlyContinue

# Найти путь к python.exe
$pythonPath = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $pythonPath) {
    Write-Host "ОШИБКА: python.exe не найден в PATH" -ForegroundColor Red
    exit 1
}

Write-Host "Python путь: $pythonPath" -ForegroundColor Green

# Добавить новое правило (INBOUND для входящих соединений)
Write-Host "`nСоздание правила firewall..." -ForegroundColor Yellow
New-NetFirewallRule `
    -DisplayName "FastAPI Uvicorn (Python)" `
    -Direction Inbound `
    -Program $pythonPath `
    -Action Allow `
    -Protocol TCP `
    -LocalPort 8000 `
    -Profile Any `
    -Description "Allow FastAPI uvicorn server on port 8000 for Android emulator access"

Write-Host "`nУспешно! Правило добавлено." -ForegroundColor Green
Write-Host "Проверьте: Панель управления → Брандмауэр → Дополнительные параметры → Правила для входящих подключений" -ForegroundColor Cyan
