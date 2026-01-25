# 1. Регистрируем нового пользователя
$registerBody = @{
    email = "user@example.com"
    password = "123456"
} | ConvertTo-Json

$registerResponse = Invoke-RestMethod -Uri "http://127.0.0.1:8000/auth/register" `
    -Method POST -Headers @{"Content-Type"="application/json"} `
    -Body $registerBody

Write-Host "Register response:" ($registerResponse | ConvertTo-Json -Depth 5)

# 2. Сохраняем access_token из ответа
$access_token = $registerResponse.access_token
Write-Host "Access Token: $access_token"

# 3. Добавляем продукт в инвентарь
$inventoryBody = @{
    name = "капуста"
    quantity = 300
    unit = "г"
    zone = "fridge"
    expiration_date = "2025-08-20"
} | ConvertTo-Json -Depth 5 -Compress

$inventoryResponse = Invoke-RestMethod -Uri "http://127.0.0.1:8000/inventory/add" `
    -Method POST `
    -Headers @{"Authorization"="Bearer $access_token"; "Content-Type"="application/json"} `
    -Body $inventoryBody

Write-Host "Inventory add response:" ($inventoryResponse | ConvertTo-Json -Depth 5)
