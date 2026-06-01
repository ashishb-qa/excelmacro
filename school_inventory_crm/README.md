# School Inventory CRM

A beginner-friendly desktop app for a school or library office. It keeps:

- Student CRM records
- Daily student attendance
- Inventory and library/school item stock
- Printable HTML reports with a custom report name and timezone

## Run on Windows

1. Install Python 3.11 or newer from <https://www.python.org/downloads/windows/>.
2. Open this folder.
3. Double-click `run_app.bat`.

On Windows, the app stores its data in:

```text
%LOCALAPPDATA%\School Inventory CRM\school_inventory_crm.sqlite3
```

Reports are generated in:

```text
%LOCALAPPDATA%\School Inventory CRM\reports
```

## Build a Windows EXE

From Command Prompt inside this folder:

```bat
build_windows_exe.bat
```

The first run installs PyInstaller. The generated app will appear under:

```text
dist\School Inventory CRM
```

## Daily Use

1. Add students in `Student CRM`.
2. Mark attendance in `Attendance`.
3. Add school/library items in `Inventory`.
4. Set report name and timezone in `Settings`.
5. Generate printable reports from `Reports`.

When a report opens in the browser, use the `Print Report` button or press `Ctrl+P`.
