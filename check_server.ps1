# Проверка что uvicorn слушает на 0.0.0.0:8000
Write-Host "=== Проверка сетевых подключений uvicorn ===" -ForegroundColor Cyan

# Проверка через netstat
Write-Host "`n1. Проверка netstat (ищем 0.0.0.0:8000 или *:8000):" -ForegroundColor Yellow
netstat -an | Select-String ":8000"

# Проверка процесса Python
Write-Host "`n2. Проверка процесса Python:" -ForegroundColor Yellow
Get-Process python -ErrorAction SilentlyContinue | Select-Object Id, ProcessName, CPU

# Тест localhost
Write-Host "`n3. Тест доступа с localhost:" -ForegroundColor Yellow
try {
    $response = Invoke-WebRequest -Uri "http://127.0.0.1:8000/openapi.json" -UseBasicParsing -TimeoutSec 5
    Write-Host "SUCCESS: localhost доступен (status $($response.StatusCode))" -ForegroundColor Green
} catch {
    Write-Host "FAIL: localhost недоступен - $($_.Exception.Message)" -ForegroundColor Red
}

# Тест LAN IP (если есть)
Write-Host "`n4. Локальный IP адрес хоста:" -ForegroundColor Yellow
$localIP = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object {$_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.*"} | Select-Object -First 1).IPAddress
if ($localIP) {
    Write-Host "Local IP: $localIP"
    try {
        $response = Invoke-WebRequest -Uri "http://${localIP}:8000/openapi.json" -UseBasicParsing -TimeoutSec 5
        Write-Host "SUCCESS: LAN IP доступен (status $($response.StatusCode))" -ForegroundColor Green
    } catch {
        Write-Host "FAIL: LAN IP недоступен - $($_.Exception.Message)" -ForegroundColor Red
        Write-Host "Возможно Windows Firewall блокирует входящие соединения" -ForegroundColor Yellow
    }
}

Write-Host "`n=== Проверка завершена ===" -ForegroundColor Cyan
