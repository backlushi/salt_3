@echo off
echo ========================================
echo Настройка русской клавиатуры в эмуляторе
echo ========================================
echo.

echo Проверка подключенных устройств...
adb devices
echo.

echo Добавление русского языка...
adb shell "settings put system system_locales ru-RU,en-US"
echo.

echo Проверка текущих языков...
adb shell "settings get system system_locales"
echo.

echo Перезапуск клавиатуры...
adb shell "am force-stop com.google.android.inputmethod.latin"
echo.

echo ========================================
echo Готово! Теперь:
echo 1. Открой любое текстовое поле в эмуляторе
echo 2. Нажми на иконку глобуса на клавиатуре
echo 3. Выбери Russian
echo ========================================
pause
