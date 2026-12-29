@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import iotmap; assert iotmap.__version__ == '2.0.1'" || goto error
"%PY%" -m unittest discover -s tests || goto error
node tests\idw.test.cjs || goto error
node tests\conditions.test.cjs || goto error
"%PY%" windows\offline.py || goto error
echo Hotovo. Pro GitHub viz RELEASE.md v dist\github-offline\RF-mapper-2.0.1
popd
exit /b 0
:error
echo Sestaveni nebylo dokonceno.
popd
exit /b 1
