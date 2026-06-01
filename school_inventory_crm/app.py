import csv
import html
import os
import sqlite3
import sys
import tempfile
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import BOTH, END, LEFT, RIGHT, TOP, StringVar, Tk, Toplevel, messagebox, filedialog
from tkinter import ttk
from zoneinfo import ZoneInfo


APP_NAME = "School Inventory CRM"
DB_NAME = "school_inventory_crm.sqlite3"
DEFAULT_TIMEZONE = "Asia/Kolkata"


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def storage_dir() -> Path:
    if sys.platform.startswith("win"):
        root = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if root:
            path = Path(root) / "School Inventory CRM"
            path.mkdir(parents=True, exist_ok=True)
            return path
    path = app_dir() / "data"
    path.mkdir(exist_ok=True)
    return path


def db_path() -> Path:
    return storage_dir() / DB_NAME


class Database:
    def __init__(self) -> None:
        self.conn = sqlite3.connect(db_path())
        self.conn.row_factory = sqlite3.Row
        self.setup()

    def setup(self) -> None:
        cur = self.conn.cursor()
        cur.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_code TEXT UNIQUE,
                first_name TEXT NOT NULL,
                last_name TEXT,
                class_name TEXT,
                section TEXT,
                phone TEXT,
                guardian_name TEXT,
                guardian_phone TEXT,
                email TEXT,
                address TEXT,
                status TEXT DEFAULT 'Active',
                notes TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                attendance_date TEXT NOT NULL,
                status TEXT NOT NULL,
                remarks TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(student_id, attendance_date),
                FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS inventory_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_code TEXT UNIQUE,
                item_name TEXT NOT NULL,
                category TEXT,
                location TEXT,
                quantity INTEGER NOT NULL DEFAULT 0,
                min_quantity INTEGER NOT NULL DEFAULT 0,
                condition_text TEXT,
                assigned_to TEXT,
                notes TEXT,
                updated_at TEXT NOT NULL
            );
            """
        )
        self.set_default("report_name", APP_NAME)
        self.set_default("timezone", DEFAULT_TIMEZONE)
        self.conn.commit()

    def set_default(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (key, value)
        )

    def get_setting(self, key: str, fallback: str = "") -> str:
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else fallback

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self.conn.commit()

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        return cur

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        return list(self.conn.execute(sql, params))


class FormDialog(Toplevel):
    def __init__(self, parent, title: str, fields: list[tuple], values: dict | None = None):
        super().__init__(parent)
        self.title(title)
        self.resizable(False, False)
        self.result = None
        self.vars = {}
        values = values or {}

        frame = ttk.Frame(self, padding=18)
        frame.pack(fill=BOTH, expand=True)

        for row, field in enumerate(fields):
            key, label, kind, choices = field
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=5)
            var = StringVar(value=str(values.get(key, "") or ""))
            self.vars[key] = var
            if kind == "choice":
                widget = ttk.Combobox(frame, textvariable=var, values=choices, state="readonly", width=34)
                if not var.get() and choices:
                    var.set(choices[0])
            elif kind == "text":
                widget = ttk.Entry(frame, textvariable=var, width=37)
            else:
                widget = ttk.Entry(frame, textvariable=var, width=37)
            widget.grid(row=row, column=1, sticky="ew", pady=5, padx=(12, 0))

        buttons = ttk.Frame(frame)
        buttons.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side=LEFT, padx=(0, 8))
        ttk.Button(buttons, text="Save", command=self.save).pack(side=LEFT)

        self.transient(parent)
        self.grab_set()
        self.wait_window()

    def save(self) -> None:
        self.result = {key: var.get().strip() for key, var in self.vars.items()}
        self.destroy()


class ReportBuilder:
    def __init__(self, db: Database):
        self.db = db

    def now_text(self) -> str:
        tz_name = self.db.get_setting("timezone", DEFAULT_TIMEZONE)
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo(DEFAULT_TIMEZONE)
            tz_name = DEFAULT_TIMEZONE
        return datetime.now(tz).strftime(f"%d %b %Y, %I:%M %p ({tz_name})")

    def write_report(self, title: str, columns: list[str], rows: list[tuple]) -> Path:
        report_name = html.escape(self.db.get_setting("report_name", APP_NAME))
        title_html = html.escape(title)
        generated = html.escape(self.now_text())
        body_rows = "\n".join(
            "<tr>" + "".join(f"<td>{html.escape(str(value or ''))}</td>" for value in row) + "</tr>"
            for row in rows
        )
        header_cells = "".join(f"<th>{html.escape(col)}</th>" for col in columns)
        doc = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>{title_html}</title>
<style>
body {{ font-family: Segoe UI, Arial, sans-serif; margin: 28px; color: #17202a; }}
.top {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 3px solid #2457a6; padding-bottom: 12px; margin-bottom: 20px; }}
.brand {{ font-size: 15px; color: #5a6778; }}
h1 {{ margin: 4px 0 0; font-size: 26px; }}
.generated {{ text-align: right; color: #5a6778; font-size: 13px; }}
table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
th {{ background: #2457a6; color: white; text-align: left; padding: 9px; }}
td {{ border-bottom: 1px solid #d9e1ee; padding: 8px 9px; vertical-align: top; }}
tr:nth-child(even) td {{ background: #f7f9fc; }}
.footer {{ margin-top: 24px; color: #6d7785; font-size: 12px; }}
@media print {{ body {{ margin: 12mm; }} button {{ display: none; }} }}
</style>
</head>
<body>
<button onclick="window.print()">Print Report</button>
<div class="top">
  <div><div class="brand">{report_name}</div><h1>{title_html}</h1></div>
  <div class="generated">Generated<br>{generated}</div>
</div>
<table>
  <thead><tr>{header_cells}</tr></thead>
  <tbody>{body_rows}</tbody>
</table>
<div class="footer">Prepared by {report_name}</div>
</body>
</html>"""
        reports_dir = storage_dir() / "reports"
        reports_dir.mkdir(exist_ok=True)
        safe_title = "".join(ch if ch.isalnum() else "_" for ch in title.lower()).strip("_")
        path = reports_dir / f"{safe_title}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
        path.write_text(doc, encoding="utf-8")
        return path


class App(Tk):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.reports = ReportBuilder(self.db)
        self.title(APP_NAME)
        self.geometry("1180x720")
        self.minsize(1000, 620)
        self.configure(bg="#edf1f7")
        self.current_student_id = None
        self.current_item_id = None
        self.setup_style()
        self.build_ui()
        self.refresh_all()

    def setup_style(self) -> None:
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TFrame", background="#edf1f7")
        style.configure("Panel.TFrame", background="#ffffff", relief="flat")
        style.configure("Title.TLabel", font=("Segoe UI", 18, "bold"), background="#edf1f7", foreground="#17202a")
        style.configure("Subtitle.TLabel", font=("Segoe UI", 10), background="#edf1f7", foreground="#5d6878")
        style.configure("TLabel", font=("Segoe UI", 10), background="#ffffff", foreground="#17202a")
        style.configure("TButton", font=("Segoe UI", 10), padding=(12, 7))
        style.configure("Primary.TButton", background="#2457a6", foreground="#ffffff")
        style.configure("Treeview", font=("Segoe UI", 10), rowheight=28)
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        style.map("Treeview", background=[("selected", "#2457a6")], foreground=[("selected", "#ffffff")])

    def build_ui(self) -> None:
        header = ttk.Frame(self, padding=(18, 16, 18, 8))
        header.pack(side=TOP, fill="x")
        ttk.Label(header, text=APP_NAME, style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text="Students, attendance, inventory, and printable reports in one simple desktop app.", style="Subtitle.TLabel").pack(anchor="w")

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill=BOTH, expand=True, padx=18, pady=(0, 18))

        self.student_tab = ttk.Frame(self.tabs, padding=12)
        self.attendance_tab = ttk.Frame(self.tabs, padding=12)
        self.inventory_tab = ttk.Frame(self.tabs, padding=12)
        self.report_tab = ttk.Frame(self.tabs, padding=12)
        self.settings_tab = ttk.Frame(self.tabs, padding=12)

        self.tabs.add(self.student_tab, text="Student CRM")
        self.tabs.add(self.attendance_tab, text="Attendance")
        self.tabs.add(self.inventory_tab, text="Inventory")
        self.tabs.add(self.report_tab, text="Reports")
        self.tabs.add(self.settings_tab, text="Settings")

        self.build_students()
        self.build_attendance()
        self.build_inventory()
        self.build_reports()
        self.build_settings()

    def toolbar(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=(0, 10))
        return bar

    def tree(self, parent, columns: list[tuple]):
        frame = ttk.Frame(parent, style="Panel.TFrame")
        frame.pack(fill=BOTH, expand=True)
        tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings")
        yscroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=yscroll.set)
        tree.pack(side=LEFT, fill=BOTH, expand=True)
        yscroll.pack(side=RIGHT, fill="y")
        for key, label, width in columns:
            tree.heading(key, text=label)
            tree.column(key, width=width, anchor="w")
        return tree

    def build_students(self) -> None:
        bar = self.toolbar(self.student_tab)
        ttk.Button(bar, text="Add Student", command=self.add_student).pack(side=LEFT, padx=(0, 8))
        ttk.Button(bar, text="Edit Selected", command=self.edit_student).pack(side=LEFT, padx=(0, 8))
        ttk.Button(bar, text="Delete Selected", command=self.delete_student).pack(side=LEFT, padx=(0, 8))
        ttk.Button(bar, text="Export CSV", command=self.export_students).pack(side=LEFT, padx=(0, 8))
        self.student_search = StringVar()
        ttk.Label(bar, text="Search").pack(side=LEFT, padx=(22, 8))
        entry = ttk.Entry(bar, textvariable=self.student_search, width=28)
        entry.pack(side=LEFT)
        entry.bind("<KeyRelease>", lambda _e: self.refresh_students())

        self.student_tree = self.tree(
            self.student_tab,
            [
                ("id", "ID", 50),
                ("student_code", "Student Code", 110),
                ("name", "Name", 180),
                ("class", "Class", 110),
                ("section", "Section", 80),
                ("phone", "Phone", 120),
                ("guardian", "Guardian", 150),
                ("status", "Status", 90),
            ],
        )

    def student_fields(self) -> list[tuple]:
        return [
            ("student_code", "Student Code", "text", None),
            ("first_name", "First Name", "text", None),
            ("last_name", "Last Name", "text", None),
            ("class_name", "Class", "text", None),
            ("section", "Section", "text", None),
            ("phone", "Student Phone", "text", None),
            ("guardian_name", "Guardian Name", "text", None),
            ("guardian_phone", "Guardian Phone", "text", None),
            ("email", "Email", "text", None),
            ("address", "Address", "text", None),
            ("status", "Status", "choice", ["Active", "Inactive", "Completed"]),
            ("notes", "Notes", "text", None),
        ]

    def add_student(self) -> None:
        dialog = FormDialog(self, "Add Student", self.student_fields(), {"status": "Active"})
        if not dialog.result:
            return
        data = dialog.result
        if not data["first_name"]:
            messagebox.showerror("Missing Information", "First name is required.")
            return
        try:
            self.db.execute(
                """
                INSERT INTO students(student_code, first_name, last_name, class_name, section, phone,
                guardian_name, guardian_phone, email, address, status, notes, created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    data["student_code"] or None,
                    data["first_name"],
                    data["last_name"],
                    data["class_name"],
                    data["section"],
                    data["phone"],
                    data["guardian_name"],
                    data["guardian_phone"],
                    data["email"],
                    data["address"],
                    data["status"],
                    data["notes"],
                    datetime.utcnow().isoformat(),
                ),
            )
        except sqlite3.IntegrityError:
            messagebox.showerror("Duplicate Student Code", "This student code already exists.")
        self.refresh_all()

    def selected_id(self, tree) -> int | None:
        selected = tree.selection()
        if not selected:
            messagebox.showinfo("Select a Record", "Please select a row first.")
            return None
        return int(tree.item(selected[0])["values"][0])

    def edit_student(self) -> None:
        student_id = self.selected_id(self.student_tree)
        if not student_id:
            return
        row = self.db.query("SELECT * FROM students WHERE id=?", (student_id,))[0]
        dialog = FormDialog(self, "Edit Student", self.student_fields(), dict(row))
        if not dialog.result:
            return
        data = dialog.result
        self.db.execute(
            """
            UPDATE students SET student_code=?, first_name=?, last_name=?, class_name=?, section=?,
            phone=?, guardian_name=?, guardian_phone=?, email=?, address=?, status=?, notes=? WHERE id=?
            """,
            (
                data["student_code"] or None,
                data["first_name"],
                data["last_name"],
                data["class_name"],
                data["section"],
                data["phone"],
                data["guardian_name"],
                data["guardian_phone"],
                data["email"],
                data["address"],
                data["status"],
                data["notes"],
                student_id,
            ),
        )
        self.refresh_all()

    def delete_student(self) -> None:
        student_id = self.selected_id(self.student_tree)
        if student_id and messagebox.askyesno("Delete Student", "Delete selected student and attendance records?"):
            self.db.execute("DELETE FROM students WHERE id=?", (student_id,))
            self.refresh_all()

    def refresh_students(self) -> None:
        self.student_tree.delete(*self.student_tree.get_children())
        term = f"%{self.student_search.get().strip()}%"
        rows = self.db.query(
            """
            SELECT * FROM students
            WHERE first_name LIKE ? OR last_name LIKE ? OR student_code LIKE ? OR class_name LIKE ?
            ORDER BY first_name, last_name
            """,
            (term, term, term, term),
        )
        for row in rows:
            self.student_tree.insert(
                "",
                END,
                values=(
                    row["id"],
                    row["student_code"] or "",
                    f"{row['first_name']} {row['last_name'] or ''}".strip(),
                    row["class_name"] or "",
                    row["section"] or "",
                    row["phone"] or "",
                    row["guardian_name"] or "",
                    row["status"] or "",
                ),
            )

    def build_attendance(self) -> None:
        bar = self.toolbar(self.attendance_tab)
        self.att_date = StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        ttk.Label(bar, text="Date").pack(side=LEFT, padx=(0, 8))
        ttk.Entry(bar, textvariable=self.att_date, width=14).pack(side=LEFT, padx=(0, 8))
        ttk.Button(bar, text="Load Date", command=self.refresh_attendance).pack(side=LEFT, padx=(0, 8))
        ttk.Button(bar, text="Mark All Present", command=lambda: self.bulk_attendance("Present")).pack(side=LEFT, padx=(0, 8))

        self.att_tree = self.tree(
            self.attendance_tab,
            [
                ("id", "Student ID", 80),
                ("name", "Student", 220),
                ("class", "Class", 120),
                ("status", "Status", 120),
                ("remarks", "Remarks", 260),
            ],
        )
        self.att_tree.bind("<Double-1>", lambda _e: self.mark_selected_attendance())

        bottom = ttk.Frame(self.attendance_tab)
        bottom.pack(fill="x", pady=(10, 0))
        ttk.Button(bottom, text="Mark Selected", command=self.mark_selected_attendance).pack(side=LEFT)
        ttk.Label(bottom, text="Double-click a student to update attendance.").pack(side=LEFT, padx=(14, 0))

    def mark_selected_attendance(self) -> None:
        student_id = self.selected_id(self.att_tree)
        if not student_id:
            return
        fields = [
            ("status", "Status", "choice", ["Present", "Absent", "Late", "Excused"]),
            ("remarks", "Remarks", "text", None),
        ]
        existing = self.db.query(
            "SELECT status, remarks FROM attendance WHERE student_id=? AND attendance_date=?",
            (student_id, self.att_date.get()),
        )
        dialog = FormDialog(self, "Mark Attendance", fields, dict(existing[0]) if existing else {"status": "Present"})
        if not dialog.result:
            return
        self.save_attendance(student_id, dialog.result["status"], dialog.result["remarks"])
        self.refresh_attendance()

    def save_attendance(self, student_id: int, status: str, remarks: str = "") -> None:
        self.db.execute(
            """
            INSERT INTO attendance(student_id, attendance_date, status, remarks, created_at)
            VALUES(?,?,?,?,?)
            ON CONFLICT(student_id, attendance_date)
            DO UPDATE SET status=excluded.status, remarks=excluded.remarks
            """,
            (student_id, self.att_date.get(), status, remarks, datetime.utcnow().isoformat()),
        )

    def bulk_attendance(self, status: str) -> None:
        for row in self.db.query("SELECT id FROM students WHERE status='Active' ORDER BY first_name"):
            self.save_attendance(row["id"], status)
        self.refresh_attendance()

    def refresh_attendance(self) -> None:
        self.att_tree.delete(*self.att_tree.get_children())
        rows = self.db.query(
            """
            SELECT s.id, s.first_name, s.last_name, s.class_name, a.status, a.remarks
            FROM students s
            LEFT JOIN attendance a ON a.student_id=s.id AND a.attendance_date=?
            WHERE s.status='Active'
            ORDER BY s.class_name, s.first_name, s.last_name
            """,
            (self.att_date.get(),),
        )
        for row in rows:
            self.att_tree.insert(
                "",
                END,
                values=(
                    row["id"],
                    f"{row['first_name']} {row['last_name'] or ''}".strip(),
                    row["class_name"] or "",
                    row["status"] or "Not Marked",
                    row["remarks"] or "",
                ),
            )

    def build_inventory(self) -> None:
        bar = self.toolbar(self.inventory_tab)
        ttk.Button(bar, text="Add Item", command=self.add_item).pack(side=LEFT, padx=(0, 8))
        ttk.Button(bar, text="Edit Selected", command=self.edit_item).pack(side=LEFT, padx=(0, 8))
        ttk.Button(bar, text="Delete Selected", command=self.delete_item).pack(side=LEFT, padx=(0, 8))
        ttk.Button(bar, text="Export CSV", command=self.export_inventory).pack(side=LEFT, padx=(0, 8))
        self.item_search = StringVar()
        ttk.Label(bar, text="Search").pack(side=LEFT, padx=(22, 8))
        entry = ttk.Entry(bar, textvariable=self.item_search, width=28)
        entry.pack(side=LEFT)
        entry.bind("<KeyRelease>", lambda _e: self.refresh_inventory())

        self.item_tree = self.tree(
            self.inventory_tab,
            [
                ("id", "ID", 50),
                ("code", "Item Code", 100),
                ("name", "Item Name", 210),
                ("category", "Category", 130),
                ("location", "Location", 120),
                ("qty", "Qty", 70),
                ("min", "Min", 70),
                ("condition", "Condition", 120),
                ("assigned", "Assigned To", 160),
            ],
        )

    def item_fields(self) -> list[tuple]:
        return [
            ("item_code", "Item Code", "text", None),
            ("item_name", "Item Name", "text", None),
            ("category", "Category", "text", None),
            ("location", "Location", "text", None),
            ("quantity", "Quantity", "text", None),
            ("min_quantity", "Minimum Quantity", "text", None),
            ("condition_text", "Condition", "choice", ["Good", "Needs Repair", "Damaged", "Lost"]),
            ("assigned_to", "Assigned To", "text", None),
            ("notes", "Notes", "text", None),
        ]

    def add_item(self) -> None:
        dialog = FormDialog(self, "Add Inventory Item", self.item_fields(), {"quantity": "0", "min_quantity": "0", "condition_text": "Good"})
        if not dialog.result:
            return
        data = dialog.result
        if not data["item_name"]:
            messagebox.showerror("Missing Information", "Item name is required.")
            return
        try:
            self.db.execute(
                """
                INSERT INTO inventory_items(item_code, item_name, category, location, quantity, min_quantity,
                condition_text, assigned_to, notes, updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                self.item_params(data),
            )
        except sqlite3.IntegrityError:
            messagebox.showerror("Duplicate Item Code", "This item code already exists.")
        self.refresh_inventory()

    def item_params(self, data: dict, item_id: int | None = None) -> tuple:
        params = (
            data["item_code"] or None,
            data["item_name"],
            data["category"],
            data["location"],
            int(data["quantity"] or 0),
            int(data["min_quantity"] or 0),
            data["condition_text"],
            data["assigned_to"],
            data["notes"],
            datetime.utcnow().isoformat(),
        )
        return params + ((item_id,) if item_id else ())

    def edit_item(self) -> None:
        item_id = self.selected_id(self.item_tree)
        if not item_id:
            return
        row = self.db.query("SELECT * FROM inventory_items WHERE id=?", (item_id,))[0]
        dialog = FormDialog(self, "Edit Inventory Item", self.item_fields(), dict(row))
        if not dialog.result:
            return
        self.db.execute(
            """
            UPDATE inventory_items SET item_code=?, item_name=?, category=?, location=?, quantity=?,
            min_quantity=?, condition_text=?, assigned_to=?, notes=?, updated_at=? WHERE id=?
            """,
            self.item_params(dialog.result, item_id),
        )
        self.refresh_inventory()

    def delete_item(self) -> None:
        item_id = self.selected_id(self.item_tree)
        if item_id and messagebox.askyesno("Delete Item", "Delete selected inventory item?"):
            self.db.execute("DELETE FROM inventory_items WHERE id=?", (item_id,))
            self.refresh_inventory()

    def refresh_inventory(self) -> None:
        self.item_tree.delete(*self.item_tree.get_children())
        term = f"%{self.item_search.get().strip()}%"
        rows = self.db.query(
            """
            SELECT * FROM inventory_items
            WHERE item_name LIKE ? OR item_code LIKE ? OR category LIKE ? OR location LIKE ?
            ORDER BY item_name
            """,
            (term, term, term, term),
        )
        for row in rows:
            self.item_tree.insert(
                "",
                END,
                values=(
                    row["id"],
                    row["item_code"] or "",
                    row["item_name"],
                    row["category"] or "",
                    row["location"] or "",
                    row["quantity"],
                    row["min_quantity"],
                    row["condition_text"] or "",
                    row["assigned_to"] or "",
                ),
            )

    def build_reports(self) -> None:
        box = ttk.Frame(self.report_tab, style="Panel.TFrame", padding=18)
        box.pack(fill="x")
        ttk.Label(box, text="Printable Reports").grid(row=0, column=0, sticky="w", columnspan=2, pady=(0, 12))
        ttk.Button(box, text="Student Directory", command=self.report_students).grid(row=1, column=0, sticky="ew", padx=(0, 10), pady=6)
        ttk.Button(box, text="Attendance Register", command=self.report_attendance).grid(row=1, column=1, sticky="ew", pady=6)
        ttk.Button(box, text="Inventory Stock", command=self.report_inventory).grid(row=2, column=0, sticky="ew", padx=(0, 10), pady=6)
        ttk.Button(box, text="Low Stock Items", command=self.report_low_stock).grid(row=2, column=1, sticky="ew", pady=6)
        box.columnconfigure(0, weight=1)
        box.columnconfigure(1, weight=1)

    def open_report(self, path: Path) -> None:
        webbrowser.open(path.as_uri())

    def report_students(self) -> None:
        rows = self.db.query(
            "SELECT student_code, first_name || ' ' || IFNULL(last_name,''), class_name, section, phone, guardian_name, status FROM students ORDER BY class_name, first_name"
        )
        path = self.reports.write_report("Student Directory", ["Code", "Name", "Class", "Section", "Phone", "Guardian", "Status"], [tuple(r) for r in rows])
        self.open_report(path)

    def report_attendance(self) -> None:
        rows = self.db.query(
            """
            SELECT a.attendance_date, s.first_name || ' ' || IFNULL(s.last_name,''), s.class_name, a.status, a.remarks
            FROM attendance a JOIN students s ON s.id=a.student_id
            ORDER BY a.attendance_date DESC, s.class_name, s.first_name
            """
        )
        path = self.reports.write_report("Attendance Register", ["Date", "Student", "Class", "Status", "Remarks"], [tuple(r) for r in rows])
        self.open_report(path)

    def report_inventory(self) -> None:
        rows = self.db.query(
            "SELECT item_code, item_name, category, location, quantity, min_quantity, condition_text, assigned_to FROM inventory_items ORDER BY category, item_name"
        )
        path = self.reports.write_report("Inventory Stock", ["Code", "Item", "Category", "Location", "Qty", "Min", "Condition", "Assigned To"], [tuple(r) for r in rows])
        self.open_report(path)

    def report_low_stock(self) -> None:
        rows = self.db.query(
            "SELECT item_code, item_name, category, location, quantity, min_quantity FROM inventory_items WHERE quantity <= min_quantity ORDER BY quantity, item_name"
        )
        path = self.reports.write_report("Low Stock Items", ["Code", "Item", "Category", "Location", "Qty", "Min"], [tuple(r) for r in rows])
        self.open_report(path)

    def build_settings(self) -> None:
        box = ttk.Frame(self.settings_tab, style="Panel.TFrame", padding=18)
        box.pack(fill="x")
        self.report_name = StringVar(value=self.db.get_setting("report_name", APP_NAME))
        self.timezone = StringVar(value=self.db.get_setting("timezone", DEFAULT_TIMEZONE))
        ttk.Label(box, text="Report Name").grid(row=0, column=0, sticky="w", pady=6)
        ttk.Entry(box, textvariable=self.report_name, width=42).grid(row=0, column=1, sticky="w", padx=(12, 0), pady=6)
        ttk.Label(box, text="Report Timezone").grid(row=1, column=0, sticky="w", pady=6)
        ttk.Entry(box, textvariable=self.timezone, width=42).grid(row=1, column=1, sticky="w", padx=(12, 0), pady=6)
        ttk.Button(box, text="Save Settings", command=self.save_settings).grid(row=2, column=1, sticky="w", padx=(12, 0), pady=(14, 0))

    def save_settings(self) -> None:
        self.db.set_setting("report_name", self.report_name.get().strip() or APP_NAME)
        self.db.set_setting("timezone", self.timezone.get().strip() or DEFAULT_TIMEZONE)
        messagebox.showinfo("Settings Saved", "Report name and timezone were saved.")

    def export_rows(self, filename: str, columns: list[str], rows: list[sqlite3.Row]) -> None:
        path = filedialog.asksaveasfilename(
            initialfile=filename,
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
        )
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(columns)
            for row in rows:
                writer.writerow([row[col] for col in columns])
        messagebox.showinfo("Export Complete", f"Saved CSV to:\n{path}")

    def export_students(self) -> None:
        rows = self.db.query("SELECT student_code, first_name, last_name, class_name, section, phone, guardian_name, guardian_phone, email, address, status, notes FROM students")
        self.export_rows("students.csv", list(rows[0].keys()) if rows else ["student_code", "first_name", "last_name", "class_name", "section", "phone", "guardian_name", "guardian_phone", "email", "address", "status", "notes"], rows)

    def export_inventory(self) -> None:
        rows = self.db.query("SELECT item_code, item_name, category, location, quantity, min_quantity, condition_text, assigned_to, notes FROM inventory_items")
        self.export_rows("inventory.csv", list(rows[0].keys()) if rows else ["item_code", "item_name", "category", "location", "quantity", "min_quantity", "condition_text", "assigned_to", "notes"], rows)

    def refresh_all(self) -> None:
        self.refresh_students()
        self.refresh_attendance()
        self.refresh_inventory()


if __name__ == "__main__":
    app = App()
    app.mainloop()
