function Invoke-ApiRequest {
    param (
        [string]$Uri,
        [string]$Method = "GET",
        [object]$Body = $null,
        [hashtable]$Headers = @{}
    )
    $Headers["Accept-Charset"] = "utf-8"
    $Headers["ContentType"] = "application/json; charset=utf-8"
    $utf8Bytes = $null
    if ($Body) {
        $jsonBody = $Body | ConvertTo-Json -Depth 10
        $utf8Bytes = [System.Text.Encoding]::UTF8.GetBytes($jsonBody)
    }
    try {
        if ($utf8Bytes) {
            $response = Invoke-WebRequest -Uri $Uri -Method $Method -Headers $Headers -ContentType "application/json; charset=utf-8" -Body $utf8Bytes
        } else {
            $response = Invoke-WebRequest -Uri $Uri -Method $Method -Headers $Headers -ContentType "application/json; charset=utf-8"
        }
        return $response.Content | ConvertFrom-Json
    } catch {
        if ($_.Exception.Response.StatusCode -eq 401) {
            Write-Host "Token expired, refreshing..."
            $refresh_body = @{ refresh_token = $refresh_token } | ConvertTo-Json -Depth 10
            $utf8BytesRefresh = [System.Text.Encoding]::UTF8.GetBytes($refresh_body)
            $new_response = Invoke-WebRequest -Uri "http://127.0.0.1:8000/auth/refresh" `
                -Method POST `
                -ContentType "application/json; charset=utf-8" `
                -Body $utf8BytesRefresh
            $script:access_token = ($new_response.Content | ConvertFrom-Json).access_token
            $Headers["Authorization"] = "Bearer $script:access_token"
            if ($utf8Bytes) {
                $response = Invoke-WebRequest -Uri $Uri -Method $Method -Headers $Headers -ContentType "application/json; charset=utf-8" -Body $utf8Bytes
            } else {
                $response = Invoke-WebRequest -Uri $Uri -Method $Method -Headers $Headers -ContentType "application/json; charset=utf-8"
            }
            return $response.Content | ConvertFrom-Json
        } else {
            throw $_
        }
    }
}

# Логин
$login_data = "username=user1@example.com&password=password123"
$utf8BytesLogin = [System.Text.Encoding]::UTF8.GetBytes($login_data)
$response = Invoke-WebRequest -Uri "http://127.0.0.1:8000/auth/login" `
    -Method POST `
    -ContentType "application/x-www-form-urlencoded; charset=utf-8" `
    -Body $utf8BytesLogin
$responseJson = $response.Content | ConvertFrom-Json
$access_token = $responseJson.access_token
$refresh_token = $responseJson.refresh_token
$user_id = $responseJson.user_id
Write-Output "Access Token: $access_token"

# Очистка покупок
Invoke-ApiRequest -Uri "http://127.0.0.1:8000/new_purchases/$user_id" -Method "DELETE" -Headers @{"Authorization" = "Bearer $access_token"}

# Заголовки
$headers = @{"Authorization" = "Bearer $access_token"}

# Добавление через чек
$body = @(
    @{name="огурцы"; quantity=200; unit="г"; is_spice=$false},
    @{name="сметана"; quantity=100; unit="г"; is_spice=$false}
)
Invoke-ApiRequest -Uri "http://127.0.0.1:8000/new_purchases/add/receipt" -Method "POST" -Body $body -Headers $headers

# Добавление через голос
$body = @{
    voice_input = "добавь 1 кг яблоко до 2025-10-01"
}
Invoke-ApiRequest -Uri "http://127.0.0.1:8000/new_purchases/add/voice" -Method "POST" -Body $body -Headers $headers

# Ручное добавление покупки
$body = @{
    name = "яблоко"
    quantity = 1
    unit = "кг"
}
Invoke-ApiRequest -Uri "http://127.0.0.1:8000/new_purchases/add" -Method "POST" -Body $body -Headers $headers

# Проверка покупок
$purchases = Invoke-ApiRequest -Uri "http://127.0.0.1:8000/new_purchases/$user_id" -Method "GET" -Headers $headers
Write-Output $purchases

# Перенос в инвентарь
if ($purchases -and $purchases.Count -gt 0) {
    $body = @{
        product_id = $purchases[0].id
        zone = "холодильник"
    }
    Invoke-ApiRequest -Uri "http://127.0.0.1:8000/new_purchases/move_to_inventory" -Method "POST" -Body $body -Headers $headers
} else {
    Write-Output "No purchases available to move to inventory"
}

# Рекомендации рецептов
Invoke-ApiRequest -Uri "http://127.0.0.1:8000/recipes/recommend?limit=5" -Method "GET" -Headers $headers

# Shopping list
Invoke-ApiRequest -Uri "http://127.0.0.1:8000/shopping_list/$user_id" -Method "GET" -Headers $headers

# История рецептов
Invoke-ApiRequest -Uri "http://127.0.0.1:8000/recipes/history/$user_id" -Method "GET" -Headers $headers

# Запуск docs
Start-Process "http://127.0.0.1:8000/docs"

# OpenAPI
Invoke-ApiRequest -Uri "http://127.0.0.1:8000/openapi.json" -Method "GET" -Headers $headers