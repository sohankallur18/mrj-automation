@echo off
set VENV_PATH=S:\data_automation\MRJ_automation\.venv
call %VENV_PATH%\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r S:\data_automation\MRJ_automation\requirements.txt
pip install paddlepaddle-gpu
echo INSTALLATION_COMPLETE
