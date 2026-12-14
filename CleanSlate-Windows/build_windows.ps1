# Run on Windows 11 (x64 or ARM64) to package CleanSlate.exe
pip install pyinstaller
pyinstaller --noconfirm --onefile --windowed --name "Clean Slate" -m cleanslate_win.gui
