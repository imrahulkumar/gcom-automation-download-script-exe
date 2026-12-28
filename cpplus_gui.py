"""Small Windows GUI for the CP PLUS recording export automation."""

from __future__ import annotations

import calendar as month_calendar
import os
import re
import subprocess
import sys
import threading
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from credential_store import load_saved_password, save_password


def find_project_root() -> Path | None:
    candidates = [Path.cwd()]
    if getattr(sys, "frozen", False):
        executable_dir = Path(sys.executable).resolve().parent
        candidates.extend((executable_dir, executable_dir.parent))
    else:
        candidates.append(Path(__file__).resolve().parent)

    checked: set[Path] = set()
    for candidate in candidates:
        for root in (candidate, candidate.parent):
            if root in checked:
                continue
            checked.add(root)
            if (root / "cpplus_login.py").is_file() and (
                root / ".venv" / "Scripts" / "python.exe"
            ).is_file():
                return root
    return None


class ExportApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("CP PLUS Video Export")
        self.root.geometry("680x700")
        self.root.minsize(600, 600)
        self.project_root = find_project_root()
        try:
            self.password_is_saved = load_saved_password() is not None
        except Exception as error:
            self.password_is_saved = False
            self.credential_error = str(error)
        else:
            self.credential_error = ""

        self.cameras = {
            camera: tk.BooleanVar(value=camera in (5, 6))
            for camera in range(1, 7)
        }
        self.export_folder = tk.StringVar(
            value=r"C:\Users\NSUT-WC\Documents\gcom-record\automation"
        )
        self.save_password = tk.BooleanVar(value=False)
        self.password = tk.StringVar()
        self.status = tk.StringVar(value="Ready")
        self.start_button: ttk.Button | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="CP PLUS Video Export", font=("Segoe UI", 16, "bold")).pack(
            anchor="w"
        )
        ttk.Label(
            outer,
            text="Choose dates from the calendar or type YYYY-MM-DD dates, separated by commas or new lines.",
            wraplength=630,
        ).pack(anchor="w", pady=(4, 12))

        ttk.Label(outer, text="Dates (YYYY-MM-DD; separate dates with commas or new lines)").pack(
            anchor="w"
        )
        self.date_text = tk.Text(outer, height=4, wrap="word", font=("Segoe UI", 10))
        self.date_text.pack(fill="x", pady=(4, 12))
        ttk.Button(outer, text="Add date from calendar", command=self._open_calendar).pack(
            anchor="w", pady=(0, 12)
        )

        camera_row = ttk.LabelFrame(outer, text="Cameras", padding=(10, 6))
        camera_row.pack(fill="x", pady=(0, 12))
        for camera in range(1, 7):
            ttk.Checkbutton(
                camera_row,
                text=f"CAM{camera}",
                variable=self.cameras[camera],
            ).pack(side="left", padx=(0, 12))

        folder_frame = ttk.LabelFrame(outer, text="Export folder", padding=10)
        folder_frame.pack(fill="x", pady=(0, 12))
        folder_row = ttk.Frame(folder_frame)
        folder_row.pack(fill="x")
        ttk.Entry(folder_row, textvariable=self.export_folder).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(folder_row, text="Browse…", command=self._browse_folder).pack(
            side="left", padx=(8, 0)
        )

        password_frame = ttk.LabelFrame(outer, text="Device password", padding=10)
        password_frame.pack(fill="x", pady=(0, 12))
        if self.password_is_saved:
            password_note = "A password is saved in Windows Credential Manager. Leave this blank to use it."
        else:
            password_note = "No saved password found. Enter the device password to continue."
        if self.credential_error:
            password_note = f"Could not check Credential Manager: {self.credential_error}"
        ttk.Label(password_frame, text=password_note, wraplength=610).pack(anchor="w", pady=(0, 6))
        ttk.Entry(password_frame, textvariable=self.password, show="•").pack(fill="x")
        ttk.Checkbutton(
            password_frame,
            text="Save or update this password in Windows Credential Manager",
            variable=self.save_password,
        ).pack(anchor="w", pady=(7, 0))

        ttk.Label(outer, text="Export format: MP4").pack(anchor="w", pady=(0, 10))

        controls = ttk.Frame(outer)
        controls.pack(fill="x")
        self.start_button = ttk.Button(controls, text="Start exports", command=self._start)
        self.start_button.pack(side="left")
        ttk.Label(controls, textvariable=self.status).pack(side="left", padx=12)

        ttk.Label(outer, text="Run log").pack(anchor="w", pady=(12, 4))
        log_frame = ttk.Frame(outer)
        log_frame.pack(fill="both", expand=True)
        self.log = tk.Text(log_frame, height=12, wrap="word", state="disabled", font=("Consolas", 9))
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=scrollbar.set)
        self.log.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def _parse_dates(self) -> list[str]:
        raw = self.date_text.get("1.0", "end").strip()
        values = [piece for piece in re.split(r"[,;\s]+", raw) if piece]
        if not values:
            raise ValueError("Enter at least one date in YYYY-MM-DD format.")
        parsed = []
        for value in values:
            try:
                parsed.append(date.fromisoformat(value).isoformat())
            except ValueError as error:
                raise ValueError(f"Invalid date: {value}. Use YYYY-MM-DD.") from error
        return parsed

    def _browse_folder(self) -> None:
        current = self.export_folder.get().strip()
        initial = current if Path(current).is_dir() else str(Path.home())
        chosen = filedialog.askdirectory(
            parent=self.root,
            title="Choose video export folder",
            initialdir=initial,
            mustexist=True,
        )
        if chosen:
            self.export_folder.set(chosen)

    def _open_calendar(self) -> None:
        popup = tk.Toplevel(self.root)
        popup.title("Choose export dates")
        popup.resizable(False, False)
        popup.transient(self.root)

        month = [date.today().year, date.today().month]
        heading = ttk.Label(popup, anchor="center", font=("Segoe UI", 11, "bold"))
        heading.pack(fill="x", padx=10, pady=(10, 6))
        navigation = ttk.Frame(popup, padding=(10, 0))
        navigation.pack(fill="x")
        days_frame = ttk.Frame(popup, padding=10)
        days_frame.pack()

        def selected_dates() -> set[str]:
            raw = self.date_text.get("1.0", "end").strip()
            values = [piece for piece in re.split(r"[,;\s]+", raw) if piece]
            selected = set()
            for value in values:
                try:
                    selected.add(date.fromisoformat(value).isoformat())
                except ValueError:
                    continue
            return selected

        def add_date(day_number: int) -> None:
            value = date(month[0], month[1], day_number).isoformat()
            if value not in selected_dates():
                current = self.date_text.get("1.0", "end").strip()
                if current:
                    self.date_text.insert("end", "\n")
                self.date_text.insert("end", value)
            render_month()

        def move_month(delta: int) -> None:
            month_index = month[0] * 12 + month[1] - 1 + delta
            month[0], zero_month = divmod(month_index, 12)
            month[1] = zero_month + 1
            render_month()

        ttk.Button(navigation, text="‹ Previous", command=lambda: move_month(-1)).pack(side="left")
        ttk.Button(navigation, text="Next ›", command=lambda: move_month(1)).pack(side="right")

        def render_month() -> None:
            year, month_number = month
            heading.configure(text=f"{month_calendar.month_name[month_number]} {year}")
            for child in days_frame.winfo_children():
                child.destroy()
            weekdays = ("Su", "Mo", "Tu", "We", "Th", "Fr", "Sa")
            for column, weekday in enumerate(weekdays):
                ttk.Label(days_frame, text=weekday, anchor="center", width=5).grid(
                    row=0, column=column, padx=1, pady=2
                )
            chosen = selected_dates()
            for row, week in enumerate(
                month_calendar.Calendar(firstweekday=6).monthdayscalendar(year, month_number),
                start=1,
            ):
                for column, day_number in enumerate(week):
                    if day_number == 0:
                        ttk.Label(days_frame, text="", width=5).grid(row=row, column=column)
                        continue
                    value = date(year, month_number, day_number).isoformat()
                    label = f"{day_number} ✓" if value in chosen else str(day_number)
                    ttk.Button(
                        days_frame,
                        text=label,
                        width=5,
                        command=lambda picked=day_number: add_date(picked),
                    ).grid(row=row, column=column, padx=1, pady=1)

        render_month()
        ttk.Button(popup, text="Done", command=popup.destroy).pack(pady=(0, 10))

    def _start(self) -> None:
        if self.project_root is None:
            messagebox.showerror(
                "Project not found",
                "Could not find cpplus_login.py and the .venv folder. Keep this EXE in the project or its dist folder.",
            )
            return
        try:
            dates = self._parse_dates()
        except ValueError as error:
            messagebox.showerror("Check the dates", str(error))
            return

        cameras = [str(number) for number, selected in self.cameras.items() if selected.get()]
        if not cameras:
            messagebox.showerror("Choose a camera", "Select at least one camera from CAM1 to CAM6.")
            return
        export_folder = self.export_folder.get().strip()
        if not export_folder:
            messagebox.showerror("Choose an export folder", "The export folder cannot be empty.")
            return

        supplied_password = self.password.get()
        if not supplied_password and not self.password_is_saved:
            messagebox.showerror("Password required", "Enter the device password or save it first.")
            return
        if self.save_password.get():
            if not supplied_password:
                messagebox.showerror(
                    "Password required", "Enter a password before choosing to save or update it."
                )
                return
            try:
                save_password(supplied_password)
                self.password_is_saved = True
            except Exception as error:
                messagebox.showerror("Could not save password", str(error))
                return

        python_path = self.project_root / ".venv" / "Scripts" / "python.exe"
        script_path = self.project_root / "cpplus_login.py"
        command = [str(python_path), str(script_path)]
        for value in dates:
            command.extend(("--date", value))
        for camera in cameras:
            command.extend(("--camera", camera))
        command.extend(("--export-folder", export_folder))

        environment = os.environ.copy()
        if supplied_password:
            environment["CPPLUS_PASSWORD"] = supplied_password

        self.password.set("")
        self.start_button.configure(state="disabled")
        self.status.set("Starting…")
        self._append_log(
            f"Starting exports for {', '.join(dates)}; cameras "
            f"{', '.join('CAM' + camera for camera in cameras)}; folder {export_folder}"
        )
        threading.Thread(
            target=self._run_process,
            args=(command, environment, self.project_root),
            daemon=True,
        ).start()

    def _run_process(self, command: list[str], environment: dict[str, str], cwd: Path) -> None:
        try:
            process = subprocess.Popen(
                command,
                cwd=str(cwd),
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            assert process.stdout is not None
            for line in process.stdout:
                self.root.after(0, self._append_log, line.rstrip())
            return_code = process.wait()
            status = "Finished" if return_code == 0 else f"Finished with errors (code {return_code})"
        except Exception as error:
            status = f"Could not start: {error}"
            self.root.after(0, self._append_log, status)
        self.root.after(0, self.status.set, status)
        self.root.after(0, self.start_button.configure, {"state": "normal"})

    def _append_log(self, line: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")


def main() -> None:
    root = tk.Tk()
    ExportApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
