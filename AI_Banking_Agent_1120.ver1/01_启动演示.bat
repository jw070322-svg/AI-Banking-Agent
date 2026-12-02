@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
for /d %%D in (*) do if exist "%%D\start_security_integrated.py" (
    pushd "%%D" || exit /b 1
    goto run
)
echo Could not find start_security_integrated.py.
pause
exit /b 1

:run
set "BANKING_MODEL_PORT=8821"
echo Banking Agent web: http://127.0.0.1:8820/
echo Keep this window open while using the app.
if not defined BANKING_PYTHON if exist "%~dp0.venv\Scripts\python.exe" set "BANKING_PYTHON=%~dp0.venv\Scripts\python.exe"
if defined BANKING_PYTHON goto custom_python
where py >nul 2>nul
if errorlevel 1 goto system_python
py -3 -X utf8 start_security_integrated.py --port 8820
goto done

:custom_python
"%BANKING_PYTHON%" -X utf8 start_security_integrated.py --port 8820
goto done

:system_python
python -X utf8 start_security_integrated.py --port 8820

:done
set "LAUNCH_EXIT=%ERRORLEVEL%"
popd
if not "%LAUNCH_EXIT%"=="0" pause
exit /b %LAUNCH_EXIT%
