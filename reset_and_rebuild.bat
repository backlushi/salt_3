@echo off
echo ========================================
echo FULL DATABASE RESET AND REBUILD
echo ========================================
echo.

echo Step 1: Deleting old database and cache...
del /Q kitchen.db 2>nul
del /Q alembic\versions\*.py 2>nul
del /Q translation_cache.json 2>nul
echo Done!
echo.

echo Step 2: Creating fresh database...
python init_db.py
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: Failed to initialize database
    pause
    exit /b 1
)
echo.

echo Step 3: Creating test user...
python recreate_user.py
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: Failed to create user
    pause
    exit /b 1
)
echo.

echo Step 4: Importing 500 recipes (may take 1-2 minutes)...
python parse_recipes.py
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: Failed to parse recipes
    pause
    exit /b 1
)
echo.

echo ========================================
echo DATABASE READY!
echo ========================================
echo.
echo Next step: python mapping_recipe_improved.py
echo (Warning: This will take 15-30 minutes due to Google Translator)
echo.
echo OR skip mapping and test with unmapped ingredients
echo.
echo Test credentials:
echo   Email: newuser@example.com
echo   Password: password123
echo.
echo Start server: python main.py
echo.
pause