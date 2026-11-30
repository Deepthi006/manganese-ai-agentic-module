@echo off
REM ============================================================
REM  Manganese AI Capstone — Stage 4 Runner
REM  Run from the project root:
REM    cd <path-to>\Manganese_AI_Capstone
REM    run_stage4.bat
REM ============================================================

echo.
echo ============================================================
echo  STAGE 4: Running Agent Orchestration Pipeline
echo ============================================================

REM Find Python
where python >nul 2>&1
if %ERRORLEVEL% == 0 (
    set PYTHON=python
) else (
    set PYTHON=python3
)

echo Using Python: %PYTHON%
echo.

REM Run the orchestrator
%PYTHON% engine\orchestrator.py

echo.
echo ============================================================
echo  STAGE 4: Running Test Suite (all stages)
echo ============================================================

%PYTHON% -m pytest tests\test_stage4_orchestration.py -v --tb=short

echo.
echo Done. Check outputs\reports\ for the JSON report.
pause
