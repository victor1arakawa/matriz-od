@echo off
rem Regera o dashboard a partir dos dados oficiais (requer Python 3.10+).
rem   build.bat            -> versao 2035: dist\matriz_od.html e validacao rapida
rem   build.bat full       -> idem, validacao completa (relê o CSV de 716 MB)
rem   build.bat 2050       -> versao PNL 2050 completa: dist\matriz_od_pnl2050.html (6 horizontes, base em data\raw\2050)
rem   build.bat pages      -> versao do GitHub Pages: docs\index.html (horizontes 2035 e 2050, ~40 MB)
rem                           na 1a vez, 2050/pages precisam de R (Rscript) e 7-Zip para abrir os arquivos da EPL
python -m pip install -q -r requirements.txt || goto :erro
if not exist vendor\leaflet.min.js python build\fetch_geo.py || goto :erro
if not exist data\geo\malha_mun.json python build\fetch_geo.py --only geo || goto :erro
if "%1"=="2050" goto :pnl2050
if "%1"=="pages" goto :pages
python build\build.py || goto :erro
if "%1"=="full" (python build\validate.py) else (python build\validate.py --quick)
goto :eof
:pnl2050
python build\build.py --config build\config_pnl2050.json || goto :erro
python build\validate_pnl2050.py || goto :erro
goto :eof
:pages
python build\build.py --config build\config_pnl2050_pages.json || goto :erro
python build\validate_pnl2050.py build\config_pnl2050_pages.json || goto :erro
type nul > docs\.nojekyll
goto :eof
:erro
echo Falhou. Veja a mensagem acima.
exit /b 1
