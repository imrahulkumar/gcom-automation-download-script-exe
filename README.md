# CP PLUS DVR video export

This Windows utility automates submitting recorded-video clip exports through a CP PLUS DVR web interface. It uses Playwright to open the DVR, sign in, choose a recording date and camera, set the export folder and MP4 format, and submit the export.

Each date and camera combination gets its own browser window. CAM5 and CAM6 are selected by default. The tool reports whether it submitted each export request; the DVR may continue processing after the request is submitted.

## Contents

- [Requirements](#requirements)
- [Set up the project](#set-up-the-project)
- [Run from PowerShell](#run-from-powershell)
- [Use the graphical interface](#use-the-graphical-interface)
- [Passwords](#passwords)
- [Configuration](#configuration)
- [Build the Windows application](#build-the-windows-application)
- [How the project works](#how-the-project-works)
- [Troubleshooting](#troubleshooting)

## Requirements

- Windows
- Python 3.10 or newer, available as `py` in PowerShell
- Network access to the DVR (default address: `https://192.168.29.142/`)
- A DVR account with permission to view and export recordings
- The CP PLUS video plug-in installed and enabled. If the Video page shows a “download and install the plug-in” message, follow its link, install the plug-in, then restart the browser before exporting.

## Set up the project

Open PowerShell in this project directory and run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
```

The project launcher uses `.venv` directly, so activating the environment is not needed. Install the build dependency only if you plan to create the GUI executable:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
```

## Run from PowerShell

The PowerShell wrapper is `run_cpplus.ps1`. A date is required for a noninteractive run; if it is omitted, the script prompts for one.

Export CAM5 and CAM6 for one date:

```powershell
.\run_cpplus.ps1 --date 2026-12-28
```

Export multiple dates (two cameras per date by default):

```powershell
.\run_cpplus.ps1 --date 2026-12-26 --date 2026-12-27
```

Export only CAM5:

```powershell
.\run_cpplus.ps1 --date 2026-12-27 --camera 5
```

Choose more than one camera by repeating `--camera`:

```powershell
.\run_cpplus.ps1 --date 2026-12-27 --camera 1 --camera 5 --camera 6
```

Dates must be valid calendar dates written as `YYYY-MM-DD`. Camera numbers are 1 through 6. Without `--camera`, the program selects CAM5 and CAM6. The number of browser windows is the number of dates multiplied by the number of selected cameras.

Choose a different export folder:

```powershell
.\run_cpplus.ps1 --date 2026-12-28 --export-folder 'D:\DVR Exports'
```

For all options and examples:

```powershell
.\.venv\Scripts\python.exe .\cpplus_login.py --help
```

## Use the graphical interface

If a built executable is available, start `dist\CPPLUS_Exporter.exe`. Keep it inside this project’s `dist` folder (or next to the project folder) so it can find `cpplus_login.py` and `.venv`.

You can also start the GUI from the project environment:

```powershell
.\.venv\Scripts\python.exe .\cpplus_gui.py
```

In the window:

1. Enter dates in `YYYY-MM-DD` format, separated by commas or new lines, or add dates with the calendar button.
2. Select one or more cameras. CAM5 and CAM6 are selected initially.
3. Enter the export folder or select an existing folder with **Browse...**.
4. Enter the DVR password if one is not already saved. The GUI clears the password field after starting.
5. Optionally select the checkbox to save or update the password in Windows Credential Manager.
6. Click **Start exports**. Progress and errors appear in the run log. Each date/camera pair opens a browser window.

The GUI submits one run to the same command-line automation described below. The GUI requires the project virtual environment and source script, even when it is launched from the packaged EXE.

## Passwords

When no password is saved and `CPPLUS_PASSWORD` is not set, the command-line program asks for the password without displaying the characters.

To save a password in Windows Credential Manager and start an export:

```powershell
.\run_cpplus.ps1 --date 2026-12-28 --save-password
```

The password is requested twice for confirmation. Future runs can use the saved credential. The GUI can save/update the credential when a password is entered and its save checkbox is selected.

Remove the saved credential:

```powershell
.\run_cpplus.ps1 --forget-password
```

The credential is stored for the current Windows user and keyed to the DVR host configured by `CPPLUS_URL`. It is not stored in the project files. If the DVR URL changes, save the password again for that host.

## Configuration

These environment variables are optional:

| Variable | Default | Description |
| --- | --- | --- |
| `CPPLUS_URL` | `https://192.168.29.142/#/` | DVR web interface URL |
| `CPPLUS_USERNAME` | `admin` | DVR login username |
| `CPPLUS_PASSWORD` | Saved credential or hidden prompt | Password for the DVR account |
| `CPPLUS_PROTOCOL` | `TCP` | Protocol selected on the login page |

Set an environment variable for the current PowerShell session, for example:

```powershell
$env:CPPLUS_URL = 'https://192.168.29.150/#/'
$env:CPPLUS_USERNAME = 'admin'
.\run_cpplus.ps1 --date 2026-12-28
```

The browser context accepts the DVR’s HTTPS certificate because local DVR interfaces commonly use certificates that are not trusted by the browser. Use the correct DVR address for your network.

The default export folder is `C:\Users\NSUT-WC\Documents\gcom-record\automation`. Set another folder with `--export-folder` or in the GUI. The folder should exist and be writable on the computer running the tool.

## Build the Windows application

With the setup steps complete, run:

```powershell
.\build_gui.ps1
```

This installs the PyInstaller dependency from `requirements-build.txt` and builds `dist\CPPLUS_Exporter.exe`. The executable is a GUI launcher; it still needs the project source script and `.venv` described above. Close a running executable before rebuilding it.

## How the project works

The files have these roles:

| File | Purpose |
| --- | --- |
| `cpplus_login.py` | Command-line entry point and Playwright workflow for login, recording date/camera selection, and MP4 export submission |
| `cpplus_gui.py` | Tkinter interface for dates, cameras, destination folder, password, and live run log; launches the command-line script |
| `credential_store.py` | Reads, writes, and removes the current user’s Windows Credential Manager entry |
| `run_cpplus.ps1` | PowerShell wrapper that runs `cpplus_login.py` using the project’s `.venv` |
| `build_gui.ps1` | Installs the build dependency and packages the GUI with PyInstaller |
| `requirements.txt` | Runtime dependency list (Playwright) |
| `requirements-build.txt` | Build dependency list (PyInstaller) |

For each requested date and camera, the automation opens a Chromium browser context, signs in if necessary, opens the Video page, selects the date and camera, uses the trim/save controls, chooses the configured export folder in the Windows picker, selects MP4, and clicks **OK**. It then waits up to 120 seconds for a browser download or a new/updated MP4 in that folder. If no file appears, the date/camera is reported as failed. If an export fails, it closes that window and retries once. Successful browser windows remain open for inspection; close them when finished. Review the console or GUI log for the resulting file path or any date/camera errors.

## Troubleshooting

**The launcher says `.venv` or Python is missing.** Run the setup commands from the project directory and confirm `.venv\Scripts\python.exe` exists.

**Playwright cannot find Chromium.** Install its browser with:

```powershell
.\.venv\Scripts\python.exe -m playwright install chromium
```

**The DVR page does not load or login fails.** Confirm the PC can reach the configured DVR URL in a browser, and check `CPPLUS_URL`, `CPPLUS_USERNAME`, `CPPLUS_PROTOCOL`, and the password. The tool needs network access to the DVR.

**The saved password is not found.** Credential Manager is per Windows user and per configured DVR host. Run `--save-password` again under the Windows account that runs the export.

**The GUI says the project cannot be found.** Keep the EXE in this project’s `dist` folder or next to the project folder. The GUI also needs the project `.venv` and `cpplus_login.py`.

**A date/camera export fails.** Check the run log or console traceback. Verify the DVR has recordings for that date, the selected camera is available, and the configured export folder exists and is writable. The program retries the failed date/camera once; a successful export for another camera or date is not rolled back.
