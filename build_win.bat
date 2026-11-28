@echo off
rem Builds the Windows audio helper audiotap_win.exe (csc.exe, the C# compiler that ships with Windows; no SDK needed).
cd /d "%~dp0"
set CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe
if not exist "%CSC%" set CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe
if not exist "%CSC%" (
  echo csc.exe not found - the .NET Framework 4 is part of Windows 10/11, please enable it in "Windows features".
  exit /b 1
)
"%CSC%" /nologo /optimize /target:exe /out:audiotap_win.exe audiotap_win.cs
if errorlevel 1 exit /b 1
echo Built audiotap_win.exe
