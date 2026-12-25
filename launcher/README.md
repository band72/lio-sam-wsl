# launcher/

The Windows side of LIO-SAM Studio, copied to `%LOCALAPPDATA%\Programs\LIO-SAM-Studio` by the installer. Windows PowerShell 5.1.

| File | |
|---|---|
| `launch.ps1` | what the shortcuts run: checks Windows, WSL and WSLg, explains problems in a message box, opens the app |
| `lio-sam-slam.ps1` | the `lio-sam-slam` command, with Windows paths turned into Linux ones |
| `common.ps1` | shared with the installer |
| `lio-sam-studio.ico` | made from `upstream/app/icons/lio-sam-studio.svg` |

Test: `powershell -ExecutionPolicy Bypass -File tests\test-windows.ps1`
