import tkinter as tk
from tkinter import ttk, messagebox
import sqlite3
from datetime import datetime
import os, subprocess, sys
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER

# ══════════════════════════════════════════════════════
#  DATABASE
# ══════════════════════════════════════════════════════
def _hash(plain):
    import bcrypt
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()

def _check(plain, hashed):
    import bcrypt
    try:
        return bcrypt.checkpw(plain.encode(), hashed.encode())
    except Exception:
        # fallback: plain text match (old accounts before hashing)
        return plain == hashed

def init_db():
    conn = sqlite3.connect("transport_system.db")
    c = conn.cursor()
    # Add role column if missing (migration)
    c.execute("""CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE, password TEXT, role TEXT)""")
    # Add 'hashed' flag column if not present
    existing_cols = [r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()]
    if "hashed" not in existing_cols:
        c.execute("ALTER TABLE users ADD COLUMN hashed INTEGER DEFAULT 0")
    # Insert default users with hashed passwords
    for uname, pwd, role in [("admin","admin123","Admin"),("manager","mgr123","Manager")]:
        row = c.execute("SELECT id,hashed FROM users WHERE username=?", (uname,)).fetchone()
        if not row:
            c.execute("INSERT INTO users (username,password,role,hashed) VALUES (?,?,?,1)",
                      (uname, _hash(pwd), role))
        elif row[1] == 0:
            # Migrate plain-text password to hash
            c.execute("UPDATE users SET password=?, hashed=1 WHERE username=?",
                      (_hash(pwd), uname))
    cols = [r[1] for r in c.execute("PRAGMA table_info(bus_history)").fetchall()]
    if cols and "permit_valid" not in cols:
        c.execute("DROP TABLE bus_history")
        cols = []
    if not cols:
        c.execute("""CREATE TABLE IF NOT EXISTS bus_history(
            slno INTEGER PRIMARY KEY AUTOINCREMENT,
            v_no TEXT, make TEXT, seating TEXT, steering TEXT,
            year_p TEXT, chasis TEXT, engine TEXT,
            permit_valid TEXT, insurance_valid TEXT,
            bus_value TEXT, ins_cover TEXT, fc_valid TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS maintenance(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        v_no TEXT, make TEXT, seating TEXT, steering TEXT,
        year_p TEXT, chasis TEXT, service_type TEXT,
        date TEXT, brand TEXT, vendor TEXT, size_cap TEXT, amount TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS bus_running(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        fuel_type TEXT, date TEXT, v_no TEXT, brand TEXT,
        start_km TEXT, end_km TEXT, total_km TEXT,
        mileage TEXT, total_mileage TEXT, diesel TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS activity_log(
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        username  TEXT,
        action    TEXT,
        detail    TEXT,
        timestamp TEXT DEFAULT (datetime('now','localtime')))""")
    conn.commit(); conn.close()

def db_exec(q, d=()):
    conn = sqlite3.connect("transport_system.db")
    conn.execute(q, d); conn.commit(); conn.close()

def db_read(q, d=()):
    conn = sqlite3.connect("transport_system.db")
    rows = conn.execute(q, d).fetchall(); conn.close(); return rows

def log_action(username, action, detail=""):
    """Write a user activity entry to activity_log table."""
    db_exec(
        "INSERT INTO activity_log (username, action, detail) VALUES (?,?,?)",
        (username, action, detail)
    )

# ══════════════════════════════════════════════════════
#  VALIDATORS
# ══════════════════════════════════════════════════════
import re

def val_required(value, field_name):
    """Check field is not empty."""
    if not str(value).strip():
        return False, f"{field_name} is required."
    return True, ""

def val_date(value, field_name="Date"):
    """Accept DD-MM-YYYY or DD/MM/YYYY. Empty = OK (optional field)."""
    if not str(value).strip():
        return True, ""
    for fmt in ("%d-%m-%Y", "%d/%m/%Y"):
        try:
            datetime.strptime(value.strip(), fmt)
            return True, ""
        except ValueError:
            pass
    return False, f"{field_name}: use DD-MM-YYYY format (e.g. 22-04-2026)."

def val_number(value, field_name="Amount", allow_empty=True):
    """Check value is a positive number."""
    if allow_empty and not str(value).strip():
        return True, ""
    try:
        if float(value) < 0:
            return False, f"{field_name} cannot be negative."
        return True, ""
    except ValueError:
        return False, f"{field_name} must be a number."

def val_km(start, end):
    """End KM must be greater than Start KM."""
    try:
        s, e = float(start), float(end)
        if e <= s:
            return False, "End KM must be greater than Start KM."
        return True, ""
    except ValueError:
        return False, "KM values must be numbers."

def run_validations(checks):
    """
    Pass a list of (ok, msg) tuples.
    Returns (True, "") if all pass, else (False, first_error_message).
    """
    for ok, msg in checks:
        if not ok:
            return False, msg
    return True, ""

# ══════════════════════════════════════════════════════
#  DESIGN TOKENS  — Gradient Purple-Blue Dark Theme
# ══════════════════════════════════════════════════════
C = {
    # Backgrounds
    "root":      "#f1f5f9",
    "sidebar":   "#ffffff",
    "topbar":    "#ffffff",
    "card":      "#ffffff",
    "card2":     "#f8fafc",
    "input":     "#f8fafc",
    "row_a":     "#ffffff",
    "row_b":     "#f8fafc",
    "sel":       "#ede9fe",
    "hover":     "#f5f3ff",

    # Accents
    "purple":    "#7c3aed",
    "purple_l":  "#9d5cf6",
    "blue":      "#3b82f6",
    "blue_l":    "#60a5fa",
    "cyan":      "#06b6d4",
    "green":     "#10b981",
    "green_l":   "#34d399",
    "amber":     "#f59e0b",
    "amber_l":   "#fbbf24",
    "rose":      "#f43f5e",
    "rose_l":    "#fb7185",
    "pink":      "#ec4899",

    # Text
    "text":      "#1e293b",
    "text2":     "#475569",
    "text3":     "#94a3b8",
    "white":     "#ffffff",

    # Borders
    "border":    "#e2e8f0",
    "border2":   "#cbd5e1",
}

# Fonts
F = {
    "title":   ("Segoe UI", 20, "bold"),
    "h1":      ("Segoe UI", 14, "bold"),
    "h2":      ("Segoe UI", 11, "bold"),
    "body":    ("Segoe UI", 10),
    "small":   ("Segoe UI", 9),
    "micro":   ("Segoe UI", 8),
    "num":     ("Segoe UI", 28, "bold"),
    "nav":     ("Segoe UI", 10, "bold"),
    "btn":     ("Segoe UI", 9, "bold"),
    "label":   ("Segoe UI", 8, "bold"),
}

SERVICE_TYPES = [
    "TYRE",
    "BATTERY",
    "TINKERING WORK",
    "TYRE RE-BUTTON",
    "DYNAMO WORK",
    "CLUTCH PLATE & COVER ASSEMBLY CHANGE WORK",
    "WATER PUMP",
    "RADIATOR SERVICE",
    "AIR DRYER WORK",
    "WIRING WORK",
    "OIL FILTER, DIESEL FILTER & AIR FILTER CHANGING WORK",
    "DIESEL FILTER & KUTTY FILTER CLEANING WORK",
    "SELF MOTOR SERVICE",
    "FULL PAINTING WORK FOR FC PURPOSE",
    "FAN BELT & COMPRESSOR CHANGE WORK",
    "MISCELLANEOUS REPAIR WORKS",
]

# ══════════════════════════════════════════════════════
#  ALERTS ENGINE
# ══════════════════════════════════════════════════════
def check_alerts():
    """
    Scan bus_history for expiring/expired documents.
    Returns list of dicts: {bus, field, msg, level}
    level = 'danger' (expired) | 'warning' (<=30 days) | 'info' (<=60 days)
    """
    alerts = []
    today  = datetime.today()
    rows   = db_read(
        "SELECT v_no, permit_valid, insurance_valid, fc_valid FROM bus_history")

    for row in rows:
        vno = row[0]
        checks = [
            (row[1], "Permit"),
            (row[2], "Insurance"),
            (row[3], "FC"),
        ]
        for value, label in checks:
            if not value or not value.strip():
                continue
            exp = None
            for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
                try:
                    exp = datetime.strptime(value.strip(), fmt)
                    break
                except ValueError:
                    pass
            if not exp:
                continue
            diff = (exp - today).days
            if diff < 0:
                alerts.append({"bus": vno, "field": label,
                                "msg": f"{label} EXPIRED {abs(diff)} day(s) ago",
                                "level": "danger"})
            elif diff <= 30:
                alerts.append({"bus": vno, "field": label,
                                "msg": f"{label} expires in {diff} day(s)",
                                "level": "warning"})
            elif diff <= 60:
                alerts.append({"bus": vno, "field": label,
                                "msg": f"{label} expires in {diff} day(s)",
                                "level": "info"})
    return alerts

# ══════════════════════════════════════════════════════
#  ANOMALY DETECTION ENGINE
# ══════════════════════════════════════════════════════
def check_anomalies():
    """
    Detect data anomalies across spending, repairs, mileage.
    Returns list of dicts: {category, bus, msg, severity, detail}
    severity = 'CRITICAL' | 'WARNING' | 'INFO'
    """
    anomalies = []
    today = datetime.today()

    # ── 1. Unusual Spending ─────────────────────────
    # Fleet average cost per service
    avg_cost_row = db_read("""
        SELECT AVG(CAST(amount AS REAL)) FROM maintenance
        WHERE amount IS NOT NULL AND amount != ''""")
    fleet_avg = avg_cost_row[0][0] or 0

    if fleet_avg > 0:
        # Single service > 3x fleet average
        high_cost = db_read("""
            SELECT v_no, service_type, date, CAST(amount AS REAL) as amt
            FROM maintenance
            WHERE CAST(amount AS REAL) > ?
            ORDER BY amt DESC LIMIT 10""", (fleet_avg * 3,))
        for r in high_cost:
            anomalies.append({
                "category": "Unusual Spending",
                "bus":      r[0],
                "severity": "CRITICAL",
                "msg":      f"Single service cost Rs.{r[3]:,.0f} — "
                            f"{round(r[3]/fleet_avg, 1)}x above fleet average",
                "detail":   f"Service: {r[1]}  |  Date: {r[2]}  |  "
                            f"Fleet avg: Rs.{fleet_avg:,.0f}"
            })

        # Monthly spend spike — this month vs last 3 months avg
        m  = today.strftime("%m")
        y  = today.strftime("%Y")
        this_month = db_read("""
            SELECT SUM(CAST(amount AS REAL)) FROM maintenance
            WHERE substr(date,4,2)=? AND substr(date,7,4)=?""", (m, y))[0][0] or 0

        past_avg_row = db_read("""
            SELECT AVG(monthly) FROM (
                SELECT SUM(CAST(amount AS REAL)) as monthly
                FROM maintenance
                WHERE date IS NOT NULL AND date != ''
                GROUP BY substr(date,7,4)||substr(date,4,2)
                ORDER BY substr(date,7,4)||substr(date,4,2) DESC
                LIMIT 4
            )""")
        past_avg = past_avg_row[0][0] or 0
        if past_avg > 0 and this_month > past_avg * 1.5:
            anomalies.append({
                "category": "Unusual Spending",
                "bus":      "Fleet-wide",
                "severity": "WARNING",
                "msg":      f"This month's spending Rs.{this_month:,.0f} is "
                            f"{round(this_month/past_avg, 1)}x above recent average",
                "detail":   f"Recent monthly avg: Rs.{past_avg:,.0f}"
            })

    # ── 2. Frequent Repairs ─────────────────────────
    # Same service type 3+ times in 90 days
    buses = db_read("SELECT DISTINCT v_no FROM maintenance")
    for b in buses:
        vno = b[0]
        repeat = db_read("""
            SELECT service_type, COUNT(*) as cnt
            FROM maintenance WHERE v_no=?
            GROUP BY service_type HAVING cnt >= 3
            ORDER BY cnt DESC""", (vno,))
        for r in repeat:
            sev = "CRITICAL" if r[1] >= 5 else "WARNING"
            anomalies.append({
                "category": "Frequent Repairs",
                "bus":      vno,
                "severity": sev,
                "msg":      f"'{r[0]}' repeated {r[1]} times — possible recurring fault",
                "detail":   "Inspect root cause. Repeated repairs may indicate deeper issue."
            })

        # Total services > 10 — high maintenance bus
        total_svc = db_read(
            "SELECT COUNT(*) FROM maintenance WHERE v_no=?", (vno,))[0][0]
        if total_svc > 10:
            anomalies.append({
                "category": "Frequent Repairs",
                "bus":      vno,
                "severity": "WARNING",
                "msg":      f"High maintenance frequency: {total_svc} total services",
                "detail":   "Consider full overhaul or replacement evaluation."
            })

    # ── 3. Low Mileage Vehicles ─────────────────────
    low_mil = db_read("""
        SELECT v_no, AVG(CAST(mileage AS REAL)) as avg,
               MIN(CAST(mileage AS REAL)) as min_m,
               COUNT(*) as trips
        FROM bus_running
        WHERE mileage IS NOT NULL AND mileage != ''
        GROUP BY v_no
        HAVING avg < 6.0""")
    for r in low_mil:
        sev = "CRITICAL" if r[1] < 4.0 else "WARNING"
        anomalies.append({
            "category": "Low Mileage",
            "bus":      r[0],
            "severity": sev,
            "msg":      f"Average mileage {r[1]:.1f} km/L over {r[3]} trips",
            "detail":   f"Minimum recorded: {r[2]:.1f} km/L. "
                        "Check engine, air filter, tyre pressure."
        })

    # ── 4. Sudden Mileage Drop ──────────────────────
    run_buses = db_read("SELECT DISTINCT v_no FROM bus_running")
    for b in run_buses:
        vno = b[0]
        logs = db_read("""
            SELECT date, CAST(mileage AS REAL) FROM bus_running
            WHERE v_no=? AND mileage IS NOT NULL AND mileage != ''
            ORDER BY date DESC LIMIT 10""", (vno,))
        mileages = [r[1] for r in logs if r[1] and r[1] > 0]
        if len(mileages) >= 3:
            recent_avg = sum(mileages[:3]) / 3
            older_avg  = sum(mileages[3:]) / len(mileages[3:]) if len(mileages) > 3 else recent_avg
            if older_avg > 0:
                drop = ((older_avg - recent_avg) / older_avg) * 100
                if drop >= 20:
                    anomalies.append({
                        "category": "Low Mileage",
                        "bus":      vno,
                        "severity": "WARNING",
                        "msg":      f"Mileage dropped {drop:.0f}% recently "
                                    f"({older_avg:.1f} → {recent_avg:.1f} km/L)",
                        "detail":   "Possible engine issue or driving pattern change."
                    })

    # ── 5. Data Anomalies ───────────────────────────
    # Zero or negative amounts
    zero_amt = db_read("""
        SELECT v_no, service_type, date FROM maintenance
        WHERE CAST(amount AS REAL) <= 0 OR amount = '' OR amount IS NULL
        LIMIT 5""")
    for r in zero_amt:
        anomalies.append({
            "category": "Data Anomaly",
            "bus":      r[0],
            "severity": "INFO",
            "msg":      f"Service entry with zero/missing amount",
            "detail":   f"Service: {r[1]}  |  Date: {r[2]}. Please update the amount."
        })

    # Trips with zero KM
    zero_km = db_read("""
        SELECT v_no, date FROM bus_running
        WHERE CAST(total_km AS REAL) <= 0 OR total_km = '' OR total_km IS NULL
        LIMIT 5""")
    for r in zero_km:
        anomalies.append({
            "category": "Data Anomaly",
            "bus":      r[0],
            "severity": "INFO",
            "msg":      f"Trip log with zero/missing KM on {r[1]}",
            "detail":   "Verify start and end KM values for this trip."
        })

    # Buses in history but no trips logged
    all_buses = {r[0] for r in db_read("SELECT v_no FROM bus_history")}
    trip_buses = {r[0] for r in db_read("SELECT DISTINCT v_no FROM bus_running")}
    no_trips = all_buses - trip_buses
    for vno in list(no_trips)[:5]:
        anomalies.append({
            "category": "Data Anomaly",
            "bus":      vno,
            "severity": "INFO",
            "msg":      "No trip logs recorded for this vehicle",
            "detail":   "Add fuel/trip logs in Running Logs tab."
        })

    # Sort: CRITICAL first
    order = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
    anomalies.sort(key=lambda x: order.get(x["severity"], 3))
    return anomalies

# ══════════════════════════════════════════════════════
#  REUSABLE WIDGETS
# ══════════════════════════════════════════════════════
class Btn(tk.Button):
    """Solid filled button."""
    def __init__(self, parent, text, cmd, bg=None, fg=None, **kw):
        self._bg = bg or C["purple"]
        self._fg = fg or C["white"]
        self._hov = self._darken(self._bg)
        super().__init__(parent, text=text, command=cmd,
            bg=self._bg, fg=self._fg,
            activebackground=self._hov, activeforeground=self._fg,
            relief="flat", bd=0, cursor="hand2",
            font=F["btn"], padx=16, pady=8, **kw)
        self.bind("<Enter>", lambda e: self.config(bg=self._hov))
        self.bind("<Leave>", lambda e: self.config(bg=self._bg))

    def _darken(self, h):
        m = {"#7c3aed":"#6d28d9","#3b82f6":"#2563eb","#10b981":"#059669",
             "#f59e0b":"#d97706","#f43f5e":"#e11d48","#ec4899":"#db2777",
             "#06b6d4":"#0891b2"}
        return m.get(h, h)

class OutlineBtn(tk.Button):
    """Ghost / outline button."""
    def __init__(self, parent, text, cmd, color=None, **kw):
        self._col = color or C["blue"]
        super().__init__(parent, text=text, command=cmd,
            bg=C["card"], fg=self._col,
            activebackground=C["hover"], activeforeground=self._col,
            relief="flat", bd=0, cursor="hand2",
            highlightthickness=1, highlightbackground=self._col,
            font=F["btn"], padx=14, pady=6, **kw)
        self.bind("<Enter>", lambda e: self.config(bg=C["hover"]))
        self.bind("<Leave>", lambda e: self.config(bg=C["card"]))

class Field(tk.Entry):
    """Styled input field."""
    def __init__(self, parent, width=18, **kw):
        super().__init__(parent, width=width,
            bg=C["input"], fg=C["text"],
            insertbackground=C["purple"],
            relief="flat", bd=0,
            highlightthickness=1,
            highlightbackground=C["border2"],
            highlightcolor=C["purple"],
            font=F["body"], **kw)
    def grid(self, **kw):
        kw.setdefault("ipady", 5); super().grid(**kw)
    def pack(self, **kw):
        kw.setdefault("ipady", 5); super().pack(**kw)

def lbl(parent, text, fg=None, font=None, bg=None, **kw):
    return tk.Label(parent, text=text,
        bg=bg or C["card"], fg=fg or C["text2"],
        font=font or F["label"], **kw)

def card(parent, accent=None, **kw):
    """Card frame with optional left accent bar."""
    kw.setdefault("bg", C["card"])
    f = tk.Frame(parent, **kw)
    if accent:
        tk.Frame(f, bg=accent, width=4).pack(side="left", fill="y")
    return f

def hline(parent, color=None, pady=6):
    tk.Frame(parent, bg=color or C["border"], height=1).pack(fill="x", pady=pady)

def badge(parent, text, bg, fg=C["white"]):
    return tk.Label(parent, text=text, bg=bg, fg=fg,
                    font=F["micro"], padx=6, pady=2)


# ══════════════════════════════════════════════════════
#  LOGIN
# ══════════════════════════════════════════════════════
class LoginWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("AKDDR TRUST — Login")
        self.root.geometry("500x620")
        self.root.resizable(False, False)
        self.root.configure(bg=C["root"])
        self.success = False
        self.username = self.role = ""
        self._build()

    def _build(self):
        # Gradient top strip
        strip = tk.Frame(self.root, height=5)
        strip.pack(fill="x")
        for i, col in enumerate(["#7c3aed","#6d28d9","#4f46e5","#3b82f6","#06b6d4"]):
            tk.Frame(strip, bg=col, width=100, height=5).pack(side="left", fill="y")

        # Logo
        logo = tk.Frame(self.root, bg=C["root"])
        logo.pack(pady=(28, 4))

        # Bus icon with purple background circle
        icon_bg = tk.Frame(logo, bg=C["purple"], width=72, height=72)
        icon_bg.pack()
        icon_bg.pack_propagate(False)
        tk.Label(icon_bg, text="🚌", bg=C["purple"],
                 font=("Segoe UI", 32)).place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(logo, text="AKDDR TRUST", bg=C["root"], fg=C["text"],
                 font=("Segoe UI", 20, "bold")).pack(pady=(8, 0))
        tk.Label(logo, text="Transport Management System", bg=C["root"],
                 fg=C["text3"], font=F["small"]).pack(pady=(2, 0))

        # Card
        frm = tk.Frame(self.root, bg=C["card"],
                       highlightthickness=1, highlightbackground=C["border2"])
        frm.pack(padx=50, pady=18, fill="x")

        inner = tk.Frame(frm, bg=C["card"])
        inner.pack(fill="x", padx=32, pady=24)

        tk.Label(inner, text="Welcome back", bg=C["card"], fg=C["text"],
                 font=F["h1"]).pack(anchor="w")
        tk.Label(inner, text="Sign in to your account", bg=C["card"],
                 fg=C["text3"], font=F["small"]).pack(anchor="w", pady=(2, 20))

        # Username
        tk.Label(inner, text="USERNAME", bg=C["card"], fg=C["text2"],
                 font=F["label"]).pack(anchor="w")
        self.u_ent = Field(inner, width=32)
        self.u_ent.pack(fill="x", pady=(4, 14))

        # Password
        tk.Label(inner, text="PASSWORD", bg=C["card"], fg=C["text2"],
                 font=F["label"]).pack(anchor="w")
        self.p_ent = Field(inner, width=32, show="*")
        self.p_ent.pack(fill="x", pady=(4, 6))

        self._show = tk.BooleanVar()
        tk.Checkbutton(inner, text="Show password", variable=self._show,
                       command=lambda: self.p_ent.config(show="" if self._show.get() else "*"),
                       bg=C["card"], fg=C["text3"], selectcolor=C["input"],
                       activebackground=C["card"], font=F["micro"],
                       bd=0, cursor="hand2").pack(anchor="w", pady=(0, 22))

        Btn(inner, "  Sign In  →", self._login, bg=C["purple"]).pack(fill="x")

        self.err = tk.Label(inner, text="", bg=C["card"], fg=C["rose"], font=F["small"])
        self.err.pack(pady=(8, 0))

        tk.Label(self.root, text="admin / admin123  or  manager / mgr123",
                 bg=C["root"], fg=C["text3"], font=F["micro"]).pack(pady=(0, 16))

        self.p_ent.bind("<Return>", lambda e: self._login())
        self.u_ent.bind("<Return>", lambda e: self.p_ent.focus())
        self.u_ent.focus()

    def _login(self):
        u, p = self.u_ent.get().strip(), self.p_ent.get().strip()
        if not u or not p:
            self.err.config(text="⚠  Please fill in both fields"); return
        # Fetch stored hash
        rows = db_read("SELECT username, password, role FROM users WHERE username=?", (u,))
        if rows and _check(p, rows[0][1]):
            self.success  = True
            self.username = rows[0][0]
            self.role     = rows[0][2]
            self.root.destroy()
        else:
            self.err.config(text="✕  Invalid credentials. Try again.")
            self.p_ent.delete(0, tk.END); self.p_ent.focus()


# ══════════════════════════════════════════════════════
#  MAIN APP
# ══════════════════════════════════════════════════════
class App:
    def __init__(self, root, username="admin", role="Admin"):
        self.root = root
        self.username = username
        self.role = role
        self.root.title("AKDDR TRUST — Transport Management System")
        self.root.geometry("1440x860")
        self.root.minsize(1100, 680)
        self.root.configure(bg=C["root"])
        # Open maximized on Windows
        try:
            self.root.state("zoomed")       # Windows — full screen maximized
        except Exception:
            try:
                self.root.attributes("-zoomed", True)  # Linux
            except Exception:
                pass
        self._active = 0
        self._frames = []
        self._svars = [tk.StringVar(value="0") for _ in range(3)]
        self._last_vno = None
        # RBAC permissions
        self._perms = {
            "Admin":   {"create","edit","delete","export","backup","manage_users","view"},
            "Manager": {"create","edit","export","view"},
            "Viewer":  {"view"},
        }
        self._setup_styles()
        self._build()
        self._refresh_all()
        self._switch(0)
        # Defer dashboard chart render until window is ready
        self.root.after(200, self._refresh_dashboard)
        # Auto-backup starts 5 seconds after launch
        self.root.after(5000, self._auto_backup)

    # ── ttk styles ──────────────────────────────────
    def _setup_styles(self):
        s = ttk.Style(); s.theme_use("clam")
        for tid, hbg, hfg in [
            ("H",  "#f5f3ff", C["purple"]),
            ("M",  "#eff6ff", C["blue"]),
            ("R",  "#fffbeb", C["amber"]),
            ("VR", "#f0fdf4", C["green"]),
            ("LOG","#f8fafc", C["text2"]),
        ]:
            s.configure(f"{tid}.TV", background=C["row_a"], foreground=C["text"],
                        fieldbackground=C["row_a"], rowheight=30, font=F["small"], borderwidth=0)
            s.configure(f"{tid}.TV.Heading", background=hbg, foreground=hfg,
                        font=F["label"], relief="flat", padding=10)
            s.map(f"{tid}.TV", background=[("selected", C["sel"])],
                  foreground=[("selected", C["purple"])])
            s.layout(f"{tid}.TV", [("Treeview.treearea", {"sticky": "nswe"})])
        s.configure("Combo.TCombobox", fieldbackground=C["input"], background=C["input"],
                    foreground=C["text"], selectbackground=C["sel"],
                    arrowcolor=C["purple_l"], borderwidth=0)
        s.map("Combo.TCombobox", fieldbackground=[("readonly", C["input"])])

    # ── Layout ──────────────────────────────────────
    def _build(self):
        self._topbar()
        body = tk.Frame(self.root, bg=C["root"])
        body.pack(fill="both", expand=True)
        self._sidebar(body)
        self._content(body)

    # ── Top bar ─────────────────────────────────────
    def _topbar(self):
        bar = tk.Frame(self.root, bg=C["topbar"], height=58)
        bar.pack(fill="x"); bar.pack_propagate(False)

        # Gradient accent line at very top
        strip = tk.Frame(self.root, height=3)
        strip.place(x=0, y=0, relwidth=1)
        for col in [C["purple"], C["blue"], C["cyan"], C["green"]]:
            tk.Frame(strip, bg=col, height=3).pack(side="left", fill="both", expand=True)

        left = tk.Frame(bar, bg=C["topbar"])
        left.pack(side="left", padx=20, fill="y")
        tk.Label(left, text="🚌", bg=C["topbar"], font=("Segoe UI", 18)).pack(side="left", pady=14)
        tk.Label(left, text="  AKDDR TRUST", bg=C["topbar"], fg=C["text"],
                 font=("Segoe UI", 14, "bold")).pack(side="left", pady=14)
        tk.Label(left, text="  BUS", bg=C["topbar"], fg=C["purple"],
                 font=("Segoe UI", 14, "bold")).pack(side="left", pady=14)

        right = tk.Frame(bar, bg=C["topbar"])
        right.pack(side="right", padx=20, fill="y")

        Btn(right, "  Logout", self._logout, bg=C["rose"]).pack(side="right", pady=12)

        tk.Label(right, text="|", bg=C["topbar"], fg=C["border2"]).pack(side="right", padx=10)

        user_f = tk.Frame(right, bg=C["topbar"])
        user_f.pack(side="right", pady=12)
        tk.Label(user_f, text=f"  {self.username}", bg=C["topbar"],
                 fg=C["text"], font=F["nav"]).pack(side="left")
        badge(user_f, self.role, C["purple"]).pack(side="left", padx=(6, 0))

        tk.Label(right, text="|", bg=C["topbar"], fg=C["border2"]).pack(side="right", padx=10)

        self._clk = tk.StringVar()
        tk.Label(right, textvariable=self._clk, bg=C["topbar"],
                 fg=C["text3"], font=F["micro"]).pack(side="right")
        self._tick()

    def _tick(self):
        self._clk.set(datetime.now().strftime("%a, %d %b %Y   %H:%M:%S"))
        self.root.after(1000, self._tick)

    def _logout(self):
        if messagebox.askyesno("Logout", "Are you sure?"):
            self.root.withdraw()
            for w in self.root.winfo_children(): w.destroy()
            lw = tk.Toplevel(self.root)
            la = LoginWindow(lw)
            self.root.wait_window(lw)
            if la.success:
                self.root.deiconify()
                App(self.root, la.username, la.role)
            else:
                self.root.destroy()

    # ── Sidebar ─────────────────────────────────────
    def _sidebar(self, parent):
        outer = tk.Frame(parent, bg=C["sidebar"], width=220)
        outer.pack(side="left", fill="y")
        outer.pack_propagate(False)

        canvas = tk.Canvas(outer, bg=C["sidebar"],
                           highlightthickness=0, width=204)
        scrollbar = ttk.Scrollbar(outer, orient="vertical",
                                   command=canvas.yview)
        sb = tk.Frame(canvas, bg=C["sidebar"])
        sb.bind("<Configure>",
                lambda e: canvas.configure(
                    scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=sb, anchor="nw", width=204)
        canvas.configure(yscrollcommand=scrollbar.set)

        # Bind scroll only when mouse is over the sidebar
        def _enter(e):
            canvas.bind_all("<MouseWheel>",
                lambda ev: canvas.yview_scroll(int(-1*(ev.delta/120)), "units"))
        def _leave(e):
            canvas.unbind_all("<MouseWheel>")

        canvas.bind("<Enter>", _enter)
        canvas.bind("<Leave>", _leave)
        sb.bind("<Enter>", _enter)
        sb.bind("<Leave>", _leave)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Stat cards
        tk.Label(sb, text="OVERVIEW", bg=C["sidebar"], fg=C["text3"],
                 font=F["label"]).pack(anchor="w", padx=18, pady=(20, 8))

        self._stat_cards = []
        for title, idx, col, icon in [
            ("Vehicles",    0, C["purple"], "🚌"),
            ("Services",    1, C["blue"],   "🔧"),
            ("Trip Logs",   2, C["amber"],  "⛽"),
        ]:
            f = tk.Frame(sb, bg=C["card"],
                         highlightthickness=1, highlightbackground=C["border"])
            f.pack(fill="x", padx=12, pady=4)
            tk.Frame(f, bg=col, width=3).pack(side="left", fill="y")
            inner = tk.Frame(f, bg=C["card"])
            inner.pack(side="left", fill="both", expand=True, padx=10, pady=8)
            tk.Label(inner, text=f"{icon}  {title}", bg=C["card"],
                     fg=C["text3"], font=F["label"]).pack(anchor="w")
            tk.Label(inner, textvariable=self._svars[idx],
                     bg=C["card"], fg=col, font=F["num"]).pack(anchor="w")

        hline(sb, C["border"], pady=14)

        # Nav
        tk.Label(sb, text="MODULES", bg=C["sidebar"], fg=C["text3"],
                 font=F["label"]).pack(anchor="w", padx=18, pady=(0, 6))

        self._nav = []
        nav_items = [
            ("�  Dashboard",    0, C["purple"]),
            ("�🚌  Bus History",  1, C["purple"]),
            ("🔧  Maintenance",  2, C["blue"]),
            ("⛽  Running Logs", 3, C["amber"]),
            ("📋  View Record",  4, C["green"]),
            ("🔔  Alerts",       5, C["rose"]),
            ("📜  Activity Log", 6, C["text2"]),
            ("👥  Users",        7, C["purple"]),
            ("🤖  Analysis",     8, C["cyan"]),
        ]
        for label, idx, col in nav_items:
            btn = tk.Button(sb, text=label, bg=C["sidebar"], fg=C["text2"],
                            activebackground=C["hover"], activeforeground=C["purple"],
                            relief="flat", bd=0, anchor="w",
                            font=F["nav"], padx=18, pady=10, cursor="hand2",
                            command=lambda i=idx: self._switch(i))
            btn.pack(fill="x")
            btn.bind("<Enter>", lambda e, b=btn, c=col: b.config(fg=c, bg=C["hover"]))
            btn.bind("<Leave>", lambda e, b=btn, i=idx: b.config(
                fg=C["purple"] if self._active == i else C["text2"],
                bg=C["card"] if self._active == i else C["sidebar"]))
            self._nav.append((btn, col))

        hline(sb, C["border"], pady=12)
        Btn(sb, "↻  Refresh All", self._refresh_all,
            bg=C["card"]).pack(fill="x", padx=12, pady=2)

        hline(sb, C["border"], pady=8)

        # Alert badge button
        self._alert_btn_var = tk.StringVar(value="🔔  Alerts")
        self._alert_btn = Btn(sb, "", self._show_alerts_tab,
                              bg=C["card"], fg=C["amber"])
        self._alert_btn.config(textvariable=self._alert_btn_var)
        self._alert_btn.pack(fill="x", padx=12, pady=2)
        self._refresh_alert_badge()   # set initial count

        hline(sb, C["border"], pady=8)

        # Backup / Restore
        tk.Label(sb, text="DATABASE", bg=C["sidebar"], fg=C["text3"],
                 font=F["label"]).pack(anchor="w", padx=18, pady=(0, 4))
        Btn(sb, "💾  Backup DB", self._backup_db,
            bg=C["card"], fg=C["blue"]).pack(fill="x", padx=12, pady=2)
        Btn(sb, "📂  Restore DB", self._restore_db,
            bg=C["card"], fg=C["amber"]).pack(fill="x", padx=12, pady=2)
        Btn(sb, "📊  Backup Status", self._show_backup_status,
            bg=C["card"], fg=C["green"]).pack(fill="x", padx=12, pady=2)

    # ── Content area ────────────────────────────────
    def _content(self, parent):
        area = tk.Frame(parent, bg=C["root"])
        area.pack(side="right", fill="both", expand=True)

        host = tk.Frame(area, bg=C["root"])
        host.pack(fill="both", expand=True, padx=16, pady=12)
        host.rowconfigure(0, weight=1)
        host.columnconfigure(0, weight=1)

        for _ in range(9):
            f = tk.Frame(host, bg=C["root"])
            f.grid(row=0, column=0, sticky="nsew")
            self._frames.append(f)

        (self.tab1, self.tab2, self.tab3, self.tab4,
         self.tab5, self.tab6, self.tab7, self.tab8,
         self.tab9) = self._frames
        self._build_dashboard()
        self._build_history()
        self._build_maintenance()
        self._build_running()
        self._build_view_record()
        self._build_alerts_tab()
        self._build_log_tab()
        self._build_users_tab()
        self._build_analysis_tab()

    def _switch(self, idx):
        self._active = idx
        for i, f in enumerate(self._frames):
            f.lift() if i == idx else f.lower()
        for i, (btn, col) in enumerate(self._nav):
            btn.config(fg=C["purple"] if i == idx else C["text2"],
                       bg=C["card"] if i == idx else C["sidebar"])
        # Refresh dashboard when switching to it
        if idx == 0:
            try: self._refresh_dashboard()
            except Exception: pass

    def can(self, action):
        """Check if current user has permission for an action."""
        return action in self._perms.get(self.role, set())

    def require(self, action):
        """Show error and return False if no permission."""
        if not self.can(action):
            messagebox.showerror("Access Denied",
                f"Your role '{self.role}' does not have '{action}' permission.")
            return False
        return True


    # ── Shared helpers ──────────────────────────────
    def _page_header(self, parent, icon, title, subtitle, color):
        hdr = tk.Frame(parent, bg=C["root"])
        hdr.pack(fill="x", pady=(0, 6))
        left = tk.Frame(hdr, bg=C["root"])
        left.pack(side="left")
        tk.Label(left, text=icon, bg=C["root"], fg=color,
                 font=("Segoe UI", 16)).pack(side="left", padx=(0, 8))
        txt = tk.Frame(left, bg=C["root"])
        txt.pack(side="left")
        tk.Label(txt, text=title, bg=C["root"], fg=C["text"],
                 font=F["h2"]).pack(anchor="w")
        tk.Label(txt, text=subtitle, bg=C["root"], fg=C["text3"],
                 font=F["micro"]).pack(anchor="w")
        tk.Frame(hdr, bg=color, height=2).pack(side="bottom", fill="x")

    def _section(self, parent, title, color):
        f = tk.Frame(parent, bg=C["card"],
                     highlightthickness=1, highlightbackground=C["border"])
        f.pack(fill="x", pady=(0, 6))
        hdr = tk.Frame(f, bg=C["card2"])
        hdr.pack(fill="x")
        tk.Frame(hdr, bg=color, width=4).pack(side="left", fill="y")
        tk.Label(hdr, text=f"  {title}", bg=C["card2"], fg=C["text"],
                 font=F["h2"]).pack(side="left", padx=8, pady=7)
        return f

    def _form_grid(self, parent, fields, cols=4):
        g = tk.Frame(parent, bg=C["card"])
        g.pack(fill="x", padx=12, pady=(4, 6))
        entries = {}
        for i, (label, key) in enumerate(fields):
            r, c = divmod(i, cols)
            tk.Label(g, text=label.upper(), bg=C["card"], fg=C["text3"],
                     font=F["label"]).grid(row=r*2, column=c, padx=(0, 12),
                                           pady=(5, 1), sticky="w")
            e = Field(g, width=17)
            e.grid(row=r*2+1, column=c, padx=(0, 12), pady=(0, 3), sticky="ew")
            g.columnconfigure(c, weight=1)
            entries[key] = e
        return entries

    def _btn_row(self, parent):
        f = tk.Frame(parent, bg=C["card"])
        f.pack(fill="x", padx=12, pady=(2, 10))
        return f

    def _tree(self, parent, tid, cols, col_widths=None):
        wrap = tk.Frame(parent, bg=C["card"],
                        highlightthickness=1, highlightbackground=C["border"])
        wrap.pack(fill="both", expand=True)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        tv = ttk.Treeview(wrap, columns=cols, show="headings", style=f"{tid}.TV")
        for i, c in enumerate(cols):
            tv.heading(c, text=c)
            w = col_widths[i] if col_widths and i < len(col_widths) else 110
            tv.column(c, width=w, anchor="center", minwidth=60)
        tv.tag_configure("a", background=C["row_a"])
        tv.tag_configure("b", background=C["row_b"])
        ys = ttk.Scrollbar(wrap, orient="vertical", command=tv.yview)
        xs = ttk.Scrollbar(wrap, orient="horizontal", command=tv.xview)
        tv.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        tv.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        return tv

    def _fill_tree(self, tv, rows):
        for i in tv.get_children(): tv.delete(i)
        for n, r in enumerate(rows):
            tv.insert("", "end", values=r, tags=("a" if n % 2 == 0 else "b",))

    def _search_bar(self, parent, placeholder, on_key, color):
        """Reusable live-search bar. Returns the Entry widget."""
        wrap = tk.Frame(parent, bg=C["card"],
                        highlightthickness=1, highlightbackground=C["border"])
        wrap.pack(fill="x", padx=0, pady=(0, 6))
        inner = tk.Frame(wrap, bg=C["card"])
        inner.pack(fill="x", padx=12, pady=6)
        tk.Label(inner, text="🔍", bg=C["card"], fg=color,
                 font=("Segoe UI", 11)).pack(side="left", padx=(0, 6))
        ent = Field(inner, width=40)
        ent.pack(side="left", ipady=4, fill="x", expand=True)
        # Placeholder
        ent.insert(0, placeholder)
        ent.config(fg=C["text3"])
        def _focus_in(e):
            if ent.get() == placeholder:
                ent.delete(0, tk.END); ent.config(fg=C["text"])
        def _focus_out(e):
            if not ent.get():
                ent.insert(0, placeholder); ent.config(fg=C["text3"])
        ent.bind("<FocusIn>",  _focus_in)
        ent.bind("<FocusOut>", _focus_out)
        ent.bind("<KeyRelease>",
                 lambda e: on_key(ent.get() if ent.get() != placeholder else ""))
        # Clear button
        Btn(inner, "✕", lambda: (ent.delete(0, tk.END),
                                  ent.insert(0, placeholder),
                                  ent.config(fg=C["text3"]),
                                  on_key("")),
            bg=C["card"], fg=C["text3"]).pack(side="right")
        return ent

    def _clear(self, *dicts):
        for d in dicts:
            for e in d.values(): e.delete(0, tk.END)

    def _update_stats(self):
        self._svars[0].set(str(db_read("SELECT COUNT(*) FROM bus_history")[0][0]))
        self._svars[1].set(str(db_read("SELECT COUNT(*) FROM maintenance")[0][0]))
        self._svars[2].set(str(db_read("SELECT COUNT(*) FROM bus_running")[0][0]))


    # ══════════════════════════════════════════════════
    #  TAB 1 — BUS HISTORY
    # ══════════════════════════════════════════════════
    def _build_history(self):
        t = self.tab2
        t.columnconfigure(0, weight=1)
        t.rowconfigure(1, weight=1)

        top = tk.Frame(t, bg=C["root"])
        top.grid(row=0, column=0, sticky="ew")
        self._page_header(top, "🚌", "Bus Registry",
                          "Register and manage all fleet vehicles", C["purple"])

        # Form card
        sec = self._section(top, "Register New Vehicle", C["purple"])
        self._hf = [
            ("Vehicle No",           "v_no"),
            ("Make / Model",         "make"),
            ("Seating Capacity",     "seating"),
            ("Steering",             "steering"),
            ("Year of Purchase",     "year_p"),
            ("Chasis No",            "chasis"),
            ("Engine No",            "engine"),
            ("Permit Valid Till",    "permit_valid"),
            ("Insurance Valid Till", "insurance_valid"),
            ("Current Bus Value",    "bus_value"),
            ("Insurance Cover",      "ins_cover"),
            ("FC Valid",             "fc_valid"),
        ]
        self.h_ent = self._form_grid(sec, self._hf, cols=4)

        br = self._btn_row(sec)
        Btn(br, "💾  Save Record", self._save_history, bg=C["purple"]).pack(side="left", padx=(0, 8))
        OutlineBtn(br, "🔍  View", self._view_single, color=C["cyan"]).pack(side="left", padx=(0, 8))
        OutlineBtn(br, "📋  View All", self._view_all, color=C["green"]).pack(side="left")
        Btn(br, "✕  Clear", lambda: self._clear(self.h_ent),
            bg=C["card"], fg=C["rose"]).pack(side="right")

        self._h_lbl = tk.Label(top, text="Click 'View' or 'View All' to load records",
                               bg=C["root"], fg=C["text3"], font=F["micro"])
        self._h_lbl.pack(anchor="w", padx=4, pady=(0, 4))

        # Table
        bot = tk.Frame(t, bg=C["root"])
        bot.grid(row=1, column=0, sticky="nsew")
        bot.columnconfigure(0, weight=1)
        bot.rowconfigure(1, weight=1)

        self._search_bar(bot, "Search by Vehicle No, Make...",
                         self._filter_history, C["purple"])

        tree_wrap = tk.Frame(bot, bg=C["root"])
        tree_wrap.pack(fill="both", expand=True)
        tree_wrap.rowconfigure(0, weight=1)
        tree_wrap.columnconfigure(0, weight=1)

        cols = ["SL.NO"] + [f[0] for f in self._hf]
        widths = [50] + [110]*12
        self.h_tv = self._tree(tree_wrap, "H", cols, widths)

    def _save_history(self):
        if not self.require("create"): return
        keys = ["v_no","make","seating","steering","year_p","chasis","engine",                "permit_valid","insurance_valid","bus_value","ins_cover","fc_valid"]
        d = [self.h_ent[k].get() for k in keys]

        ok, msg = run_validations([
            val_required(d[0], "Vehicle No"),
            val_required(d[1], "Make"),
            val_number(d[9], "Bus Value"),
        ])
        if not ok:
            messagebox.showwarning("Validation Error", msg); return

        db_exec("INSERT INTO bus_history (v_no,make,seating,steering,year_p,chasis,engine,"
                "permit_valid,insurance_valid,bus_value,ins_cover,fc_valid) VALUES "
                "(?,?,?,?,?,?,?,?,?,?,?,?)", d)
        self._last_vno = d[0].strip()
        log_action(self.username, "SAVE_BUS", f"Vehicle: {self._last_vno}")
        messagebox.showinfo("AKDDR TRUST", f"✅  Vehicle '{self._last_vno}' registered!")
        self._clear(self.h_ent)
        self._h_lbl.config(text=f"Saved. Click View / View All.", fg=C["green"])
        self._update_stats()

    def _view_single(self):
        vno = self.h_ent["v_no"].get().strip() or self._last_vno
        if not vno:
            messagebox.showwarning("AKDDR TRUST", "Enter a Vehicle No first."); return
        rows = db_read("SELECT slno,v_no,make,seating,steering,year_p,chasis,engine,"
                       "permit_valid,insurance_valid,bus_value,ins_cover,fc_valid "
                       "FROM bus_history WHERE v_no=?", (vno,))
        self._fill_tree(self.h_tv, rows)
        self._h_lbl.config(text=f"Showing {len(rows)} record(s) for: {vno}", fg=C["cyan"])

    def _view_all(self):
        rows = db_read("SELECT slno,v_no,make,seating,steering,year_p,chasis,engine,"
                       "permit_valid,insurance_valid,bus_value,ins_cover,fc_valid "
                       "FROM bus_history")
        self._fill_tree(self.h_tv, rows)
        self._svars[0].set(str(len(rows)))
        self._h_lbl.config(text=f"Showing all {len(rows)} vehicle(s)", fg=C["green"])

    def _filter_history(self, keyword):
        kw = keyword.strip().lower()
        if not kw:
            self._view_all(); return
        rows = db_read(
            "SELECT slno,v_no,make,seating,steering,year_p,chasis,engine,"
            "permit_valid,insurance_valid,bus_value,ins_cover,fc_valid "
            "FROM bus_history WHERE LOWER(v_no) LIKE ? OR LOWER(make) LIKE ? "
            "OR LOWER(chasis) LIKE ? OR LOWER(engine) LIKE ?",
            (f"%{kw}%", f"%{kw}%", f"%{kw}%", f"%{kw}%"))
        self._fill_tree(self.h_tv, rows)
        self._h_lbl.config(text=f"{len(rows)} result(s) for '{keyword}'",
                           fg=C["blue"])


    # ══════════════════════════════════════════════════
    #  TAB 2 — MAINTENANCE
    # ══════════════════════════════════════════════════
    def _build_maintenance(self):
        t = self.tab3
        t.columnconfigure(0, weight=1)
        t.rowconfigure(1, weight=1)

        top = tk.Frame(t, bg=C["root"])
        top.grid(row=0, column=0, sticky="ew")
        self._page_header(top, "🔧", "Maintenance",
                          "Track all service and repair records", C["blue"])

        # Vehicle info section
        sec = self._section(top, "Vehicle Details", C["blue"])
        id_fields = [
            ("Vehicle No",       "v_no"),
            ("Make / Model",     "make"),
            ("Seating Capacity", "seating"),
            ("Steering",         "steering"),
            ("Year of Purchase", "year_p"),
            ("Chasis No",        "chasis"),
        ]
        self.m_ent = self._form_grid(sec, id_fields, cols=6)
        self.m_ent["v_no"].bind("<FocusOut>", self._fetch_bus)
        self.m_ent["v_no"].bind("<Return>",   self._fetch_bus)

        # Info strip
        self._m_strip = tk.Label(sec, text="  Enter Vehicle No to auto-fill details",
                                  bg=C["card2"], fg=C["text3"], font=F["micro"],
                                  anchor="w", pady=6)
        self._m_strip.pack(fill="x", padx=16, pady=(0, 8))

        # Service section
        sec2 = self._section(top, "Service Details", C["blue"])

        # Service type combobox
        svc_f = tk.Frame(sec2, bg=C["card"])
        svc_f.pack(fill="x", padx=16, pady=(8, 6))
        tk.Label(svc_f, text="SERVICE TYPE", bg=C["card"], fg=C["text3"],
                 font=F["label"]).pack(anchor="w")
        cb_wrap = tk.Frame(svc_f, bg=C["input"],
                           highlightthickness=1, highlightbackground=C["border2"])
        cb_wrap.pack(anchor="w", pady=(4, 0))
        self.m_svc = ttk.Combobox(cb_wrap, values=SERVICE_TYPES, width=60,
                                   state="readonly", font=F["body"],
                                   style="Combo.TCombobox")
        self.m_svc.pack(padx=2, pady=4)

        det_fields = [
            ("Date (DD-MM-YYYY)", "date"),
            ("Brand",             "brand"),
            ("Vendor",            "vendor"),
            ("Size / Capacity",   "size_cap"),
            ("Amount (Rs.)",      "amount"),
        ]
        self.m_det = self._form_grid(sec2, det_fields, cols=5)

        br = self._btn_row(sec2)
        Btn(br, "💾  Save Entry", self._save_maint, bg=C["blue"]).pack(side="left", padx=(0, 8))
        Btn(br, "🧾  Bill Preview", self._bill, bg=C["purple"]).pack(side="left", padx=(0, 8))
        OutlineBtn(br, "↻  Refresh", self._view_maint, color=C["blue"]).pack(side="left")
        Btn(br, "✕  Clear",
            lambda: (self._clear(self.m_ent, self.m_det), self.m_svc.set("")),
            bg=C["card"], fg=C["rose"]).pack(side="right")

        # Table
        bot = tk.Frame(t, bg=C["root"])
        bot.grid(row=1, column=0, sticky="nsew")
        bot.columnconfigure(0, weight=1)
        bot.rowconfigure(1, weight=1)

        self._search_bar(bot, "Search by Vehicle No, Service Type, Vendor...",
                         self._filter_maint, C["blue"])

        tree_wrap_m = tk.Frame(bot, bg=C["root"])
        tree_wrap_m.pack(fill="both", expand=True)
        tree_wrap_m.rowconfigure(0, weight=1)
        tree_wrap_m.columnconfigure(0, weight=1)

        cols = ["ID", "Vehicle No", "Make", "Seating", "Steering",
                "Year", "Chasis No", "Service Type",
                "Date", "Brand", "Vendor", "Size/Cap", "Amount"]
        widths = [45, 90, 90, 70, 70, 60, 90, 200, 90, 90, 100, 80, 80]
        self.m_tv = self._tree(tree_wrap_m, "M", cols, widths)

    def _fetch_bus(self, event=None):
        vno = self.m_ent["v_no"].get().strip()
        if not vno: return
        rows = db_read("SELECT v_no,make,seating,steering,year_p,chasis,engine,"
                       "permit_valid,insurance_valid,bus_value,ins_cover,fc_valid "
                       "FROM bus_history WHERE v_no=?", (vno,))
        if rows:
            r = rows[0]
            self._m_strip.config(
                text=f"  🚌  {r[0]}  |  Make: {r[1]}  |  Seating: {r[2]}  |  "
                     f"Steering: {r[3]}  |  Year: {r[4]}  |  Chasis: {r[5]}  |  "
                     f"Engine: {r[6]}  |  Permit: {r[7]}  |  FC: {r[11]}",
                fg=C["green"])
            for key, val in [("make",r[1]),("seating",r[2]),
                              ("steering",r[3]),("year_p",r[4]),("chasis",r[5])]:
                if not self.m_ent[key].get():
                    self.m_ent[key].insert(0, val)
        else:
            self._m_strip.config(text=f"  ⚠  Vehicle '{vno}' not found in Bus History",
                                  fg=C["amber"])

    def _save_maint(self):
        if not self.require("create"): return
        vno = self.m_ent["v_no"].get()
        svc = self.m_svc.get()
        amt = self.m_det["amount"].get()
        dte = self.m_det["date"].get()

        ok, msg = run_validations([
            val_required(vno, "Vehicle No"),
            val_required(svc, "Service Type"),
            val_date(dte, "Date"),
            val_number(amt, "Amount"),
        ])
        if not ok:
            messagebox.showwarning("Validation Error", msg); return

        d = (vno, self.m_ent["make"].get(),
             self.m_ent["seating"].get(), self.m_ent["steering"].get(),
             self.m_ent["year_p"].get(), self.m_ent["chasis"].get(),
             svc, dte,
             self.m_det["brand"].get(), self.m_det["vendor"].get(),
             self.m_det["size_cap"].get(), amt)
        db_exec("INSERT INTO maintenance (v_no,make,seating,steering,year_p,chasis,"
                "service_type,date,brand,vendor,size_cap,amount) VALUES "
                "(?,?,?,?,?,?,?,?,?,?,?,?)", d)
        log_action(self.username, "SAVE_MAINTENANCE",
                   f"Vehicle: {vno} | Service: {svc} | Amount: {amt}")

        # Auto bill check
        try:
            amt_f = float(amt)
            check = self._check_bill(svc, amt_f, vno)
            if check["verdict"] in ("SUSPICIOUS", "OVERPRICED"):
                messagebox.showwarning("Bill Alert",
                    f"⚠  {check['verdict']}: {check['reasons'][0]}\n\n"
                    f"Tip: {check['recommendations'][0]}")
        except Exception:
            pass

        self._view_maint()
        self._update_stats()
        messagebox.showinfo("AKDDR TRUST", "✅  Maintenance entry saved!")
        self._clear(self.m_ent, self.m_det); self.m_svc.set("")
        self._m_strip.config(text="  Entry saved. Data shown below.", fg=C["green"])

    def _view_maint(self):
        rows = db_read("SELECT id,v_no,make,seating,steering,year_p,chasis,"
                       "service_type,date,brand,vendor,size_cap,amount FROM maintenance")
        self._fill_tree(self.m_tv, rows)
        self._svars[1].set(str(len(rows)))

    def _filter_maint(self, keyword):
        kw = keyword.strip().lower()
        if not kw:
            self._view_maint(); return
        rows = db_read(
            "SELECT id,v_no,make,seating,steering,year_p,chasis,"
            "service_type,date,brand,vendor,size_cap,amount FROM maintenance "
            "WHERE LOWER(v_no) LIKE ? OR LOWER(service_type) LIKE ? "
            "OR LOWER(vendor) LIKE ? OR LOWER(brand) LIKE ?",
            (f"%{kw}%", f"%{kw}%", f"%{kw}%", f"%{kw}%"))
        self._fill_tree(self.m_tv, rows)


    # ── Bill ────────────────────────────────────────
    def _bill(self):
        vno = self.m_ent["v_no"].get() or "—"
        mke = self.m_ent["make"].get() or "—"
        svc = self.m_svc.get()         or "—"
        dte = self.m_det["date"].get() or datetime.now().strftime("%d-%m-%Y")
        brd = self.m_det["brand"].get()    or "—"
        vnd = self.m_det["vendor"].get()   or "—"
        sze = self.m_det["size_cap"].get() or "—"
        amt = self.m_det["amount"].get()   or "0"

        win = tk.Toplevel(self.root)
        win.title("Bill Preview")
        win.geometry("540x580")
        win.configure(bg=C["root"])
        win.resizable(False, False)
        win.grab_set()

        # Header strip
        strip = tk.Frame(win, height=4)
        strip.pack(fill="x")
        for col in [C["purple"], C["blue"], C["cyan"], C["green"]]:
            tk.Frame(strip, bg=col, height=4).pack(side="left", fill="both", expand=True)

        hdr = tk.Frame(win, bg=C["topbar"])
        hdr.pack(fill="x")
        tk.Label(hdr, text="🧾  Service Bill", bg=C["topbar"], fg=C["text"],
                 font=F["h1"]).pack(side="left", padx=20, pady=14)
        tk.Label(hdr, text=datetime.now().strftime("%d %b %Y  %H:%M"),
                 bg=C["topbar"], fg=C["text3"], font=F["micro"]).pack(side="right", padx=20)

        body = tk.Frame(win, bg=C["card"])
        body.pack(fill="both", expand=True, padx=20, pady=16)

        rows_data = [
            ("Vehicle No",   vno, C["purple_l"]),
            ("Make / Model", mke, C["text"]),
            ("Service Type", svc, C["blue_l"]),
            ("Date",         dte, C["text"]),
            ("Brand",        brd, C["text"]),
            ("Vendor",       vnd, C["text"]),
            ("Size / Cap",   sze, C["text"]),
        ]
        for label, val, col in rows_data:
            row = tk.Frame(body, bg=C["card"])
            row.pack(fill="x", pady=3)
            tk.Label(row, text=label, bg=C["card"], fg=C["text3"],
                     font=F["label"], width=16, anchor="w").pack(side="left")
            tk.Frame(row, bg=C["border2"], width=1).pack(side="left", fill="y", padx=8)
            tk.Label(row, text=val, bg=C["card"], fg=col,
                     font=F["body"]).pack(side="left")

        tk.Frame(body, bg=C["purple"], height=1).pack(fill="x", pady=12)
        tot = tk.Frame(body, bg=C["card"])
        tot.pack(fill="x")
        tk.Label(tot, text="TOTAL AMOUNT", bg=C["card"], fg=C["text3"],
                 font=F["label"]).pack(side="left")
        tk.Label(tot, text=f"Rs. {amt}", bg=C["card"], fg=C["green"],
                 font=("Segoe UI", 18, "bold")).pack(side="right")

        bf = tk.Frame(win, bg=C["root"])
        bf.pack(fill="x", padx=20, pady=14)
        bill_d = {"vno":vno,"make":mke,"service":svc,"date":dte,
                  "brand":brd,"vendor":vnd,"size":sze,"amount":amt}
        Btn(bf, "⬇  Download PDF",
            lambda: self._pdf(bill_d, win), bg=C["blue"]).pack(side="left", padx=(0, 10))
        Btn(bf, "✕  Close", win.destroy, bg=C["rose"]).pack(side="right")

    def _pdf(self, d, parent=None):
        fname = f"Bill_{d['vno']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        fpath = os.path.join(os.getcwd(), fname)
        doc = SimpleDocTemplate(fpath, pagesize=A4,
                                rightMargin=2*cm, leftMargin=2*cm,
                                topMargin=2*cm, bottomMargin=2*cm)
        story = []
        ts = ParagraphStyle("t", fontSize=20, fontName="Helvetica-Bold",
                            textColor=colors.HexColor("#7c3aed"),
                            alignment=TA_CENTER, spaceAfter=4)
        ss = ParagraphStyle("s", fontSize=9, fontName="Helvetica",
                            textColor=colors.HexColor("#64748b"),
                            alignment=TA_CENTER, spaceAfter=16)
        story += [Paragraph("AKDDR TRUST — Service Bill", ts),
                  Paragraph(f"Generated: {datetime.now().strftime('%d %B %Y  %H:%M')}", ss),
                  Spacer(1, 0.3*cm)]
        data = [["Field","Details"],
                ["Vehicle No", d["vno"]], ["Make", d["make"]],
                ["Service Type", d["service"]], ["Date", d["date"]],
                ["Brand", d["brand"]], ["Vendor", d["vendor"]],
                ["Size / Cap", d["size"]]]
        tbl = Table(data, colWidths=[5*cm, 12*cm])
        tbl.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#12122b")),
            ("TEXTCOLOR",(0,0),(-1,0),colors.HexColor("#7c3aed")),
            ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),
            ("FONTSIZE",(0,0),(-1,-1),10),
            ("ALIGN",(0,0),(-1,-1),"LEFT"),
            ("FONTNAME",(0,1),(0,-1),"Helvetica-Bold"),
            ("TEXTCOLOR",(0,1),(0,-1),colors.HexColor("#94a3b8")),
            ("TEXTCOLOR",(1,1),(1,-1),colors.HexColor("#e2e8f0")),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),
             [colors.HexColor("#16163a"),colors.HexColor("#1a1a40")]),
            ("GRID",(0,0),(-1,-1),0.5,colors.HexColor("#2d2d6b")),
            ("TOPPADDING",(0,0),(-1,-1),8),
            ("BOTTOMPADDING",(0,0),(-1,-1),8),
            ("LEFTPADDING",(0,0),(-1,-1),12),
        ]))
        story.append(tbl); story.append(Spacer(1, 0.5*cm))
        tot = Table([["TOTAL AMOUNT", f"Rs. {d['amount']}"]],
                    colWidths=[5*cm, 12*cm])
        tot.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,-1),colors.HexColor("#0d0d1a")),
            ("TEXTCOLOR",(0,0),(0,0),colors.HexColor("#94a3b8")),
            ("TEXTCOLOR",(1,0),(1,0),colors.HexColor("#10b981")),
            ("FONTNAME",(0,0),(-1,-1),"Helvetica-Bold"),
            ("FONTSIZE",(1,0),(1,0),16),
            ("ALIGN",(1,0),(1,0),"RIGHT"),
            ("TOPPADDING",(0,0),(-1,-1),12),("BOTTOMPADDING",(0,0),(-1,-1),12),
            ("LEFTPADDING",(0,0),(-1,-1),12),("RIGHTPADDING",(0,0),(-1,-1),12),
            ("LINEABOVE",(0,0),(-1,0),1.5,colors.HexColor("#7c3aed")),
        ]))
        story.append(tot)
        doc.build(story)
        try:
            if sys.platform == "win32": os.startfile(fpath)
            elif sys.platform == "darwin": subprocess.call(["open", fpath])
            else: subprocess.call(["xdg-open", fpath])
        except Exception: pass
        messagebox.showinfo("AKDDR TRUST", f"✅  PDF saved:\n{fpath}")
        if parent: parent.destroy()


    # ══════════════════════════════════════════════════
    #  TAB 3 — RUNNING LOGS
    # ══════════════════════════════════════════════════
    def _build_running(self):
        t = self.tab4
        t.columnconfigure(0, weight=1)
        t.rowconfigure(1, weight=1)

        top = tk.Frame(t, bg=C["root"])
        top.grid(row=0, column=0, sticky="ew")
        self._page_header(top, "⛽", "Running Logs",
                          "Daily fuel and trip mileage tracking", C["amber"])

        sec = self._section(top, "New Trip Entry", C["amber"])
        r_fields = [
            ("Fuel Type",      "fuel"),
            ("Date",           "date"),
            ("Vehicle No",     "v_no"),
            ("Brand",          "brand"),
            ("Start KM",       "start_km"),
            ("End KM",         "end_km"),
            ("Total KM",       "total_km"),
            ("Mileage (km/l)", "mileage"),
            ("Total Mileage",  "total_mileage"),
            ("Diesel (Ltrs)",  "diesel"),
        ]
        self._rf = r_fields
        self.r_ent = self._form_grid(sec, r_fields, cols=5)
        self.r_ent["start_km"].bind("<FocusOut>", self._calc_km)
        self.r_ent["end_km"].bind("<FocusOut>",   self._calc_km)

        br = self._btn_row(sec)
        Btn(br, "💾  Save Trip", self._save_run, bg=C["amber"], fg=C["root"]).pack(side="left", padx=(0, 8))
        OutlineBtn(br, "↻  Refresh", self._view_run, color=C["amber"]).pack(side="left")
        Btn(br, "✕  Clear", lambda: self._clear(self.r_ent),
            bg=C["card"], fg=C["rose"]).pack(side="right")

        bot = tk.Frame(t, bg=C["root"])
        bot.grid(row=1, column=0, sticky="nsew")
        bot.columnconfigure(0, weight=1)
        bot.rowconfigure(1, weight=1)

        self._search_bar(bot, "Search by Vehicle No, Fuel Type, Brand...",
                         self._filter_run, C["amber"])

        tree_wrap_r = tk.Frame(bot, bg=C["root"])
        tree_wrap_r.pack(fill="both", expand=True)
        tree_wrap_r.rowconfigure(0, weight=1)
        tree_wrap_r.columnconfigure(0, weight=1)
        cols = [f[0] for f in r_fields]
        self.r_tv = self._tree(tree_wrap_r, "R", cols)

    def _calc_km(self, event=None):
        try:
            s = float(self.r_ent["start_km"].get())
            e = float(self.r_ent["end_km"].get())
            self.r_ent["total_km"].delete(0, tk.END)
            self.r_ent["total_km"].insert(0, str(round(e - s, 1)))
        except ValueError: pass

    def _save_run(self):
        if not self.require("create"): return
        keys = ["fuel","date","v_no","brand","start_km","end_km",
                "total_km","mileage","total_mileage","diesel"]
        d = [self.r_ent[k].get() for k in keys]

        ok, msg = run_validations([
            val_required(d[2], "Vehicle No"),
            val_required(d[0], "Fuel Type"),
            val_date(d[1], "Date"),
            val_number(d[4], "Start KM", allow_empty=False),
            val_number(d[5], "End KM",   allow_empty=False),
            val_km(d[4], d[5]),
            val_number(d[9], "Diesel"),
        ])
        if not ok:
            messagebox.showwarning("Validation Error", msg); return

        db_exec("INSERT INTO bus_running (fuel_type,date,v_no,brand,start_km,end_km,"
                "total_km,mileage,total_mileage,diesel) VALUES (?,?,?,?,?,?,?,?,?,?)", d)
        log_action(self.username, "SAVE_TRIP",
                   f"Vehicle: {d[2]} | Date: {d[1]} | KM: {d[6]}")
        messagebox.showinfo("AKDDR TRUST", "✅  Trip log saved!")
        self._clear(self.r_ent)
        self._view_run(); self._update_stats()

    def _view_run(self):
        rows = db_read("SELECT fuel_type,date,v_no,brand,start_km,end_km,"
                       "total_km,mileage,total_mileage,diesel FROM bus_running")
        self._fill_tree(self.r_tv, rows)
        self._svars[2].set(str(len(rows)))

    def _filter_run(self, keyword):
        kw = keyword.strip().lower()
        if not kw:
            self._view_run(); return
        rows = db_read(
            "SELECT fuel_type,date,v_no,brand,start_km,end_km,"
            "total_km,mileage,total_mileage,diesel FROM bus_running "
            "WHERE LOWER(v_no) LIKE ? OR LOWER(fuel_type) LIKE ? OR LOWER(brand) LIKE ?",
            (f"%{kw}%", f"%{kw}%", f"%{kw}%"))
        self._fill_tree(self.r_tv, rows)

    # ══════════════════════════════════════════════════
    #  TAB 4 — VIEW RECORD
    # ══════════════════════════════════════════════════
    def _build_view_record(self):
        t = self.tab5
        t.columnconfigure(0, weight=1)
        t.rowconfigure(1, weight=1)

        top = tk.Frame(t, bg=C["root"])
        top.grid(row=0, column=0, sticky="ew")
        self._page_header(top, "📋", "View Record",
                          "Full service history for any vehicle", C["green"])

        # ── Search card ─────────────────────────────
        search_card = tk.Frame(top, bg=C["card"],
                               highlightthickness=1, highlightbackground=C["border"])
        search_card.pack(fill="x", pady=(0, 6))

        sf = tk.Frame(search_card, bg=C["card"])
        sf.pack(fill="x", padx=16, pady=(10, 8))

        # Row 1: Vehicle No + Date range
        r1 = tk.Frame(sf, bg=C["card"])
        r1.pack(fill="x")

        # Vehicle No
        vf = tk.Frame(r1, bg=C["card"])
        vf.pack(side="left", padx=(0, 20))
        tk.Label(vf, text="VEHICLE NUMBER", bg=C["card"],
                 fg=C["text3"], font=F["label"]).pack(anchor="w")
        self.vr_ent = Field(vf, width=20)
        self.vr_ent.pack(anchor="w", pady=(4, 0), ipady=6)

        # From Date
        ff = tk.Frame(r1, bg=C["card"])
        ff.pack(side="left", padx=(0, 12))
        tk.Label(ff, text="FROM DATE (DD-MM-YYYY)", bg=C["card"],
                 fg=C["text3"], font=F["label"]).pack(anchor="w")
        self.vr_from = Field(ff, width=16)
        self.vr_from.pack(anchor="w", pady=(4, 0), ipady=6)

        # To Date
        tf2 = tk.Frame(r1, bg=C["card"])
        tf2.pack(side="left", padx=(0, 20))
        tk.Label(tf2, text="TO DATE (DD-MM-YYYY)", bg=C["card"],
                 fg=C["text3"], font=F["label"]).pack(anchor="w")
        self.vr_to = Field(tf2, width=16)
        self.vr_to.pack(anchor="w", pady=(4, 0), ipady=6)

        # Buttons
        bf = tk.Frame(r1, bg=C["card"])
        bf.pack(side="left", anchor="s", pady=(0, 0))
        Btn(bf, "🔍  Search", self._vr_search, bg=C["green"]).pack(side="left", padx=(0, 8))
        Btn(bf, "✕  Clear",  self._vr_clear,
            bg=C["card"], fg=C["rose"]).pack(side="left")

        self.vr_ent.bind("<Return>", lambda e: self._vr_search())

        # Bus info strip
        self._vr_bus_strip = tk.Label(top,
            text="  Enter Vehicle Number and click Search",
            bg=C["card2"], fg=C["text3"], font=F["micro"], anchor="w", pady=7)
        self._vr_bus_strip.pack(fill="x", pady=(0, 6))

        # ── Results ─────────────────────────────────
        bot = tk.Frame(t, bg=C["root"])
        bot.grid(row=1, column=0, sticky="nsew")
        bot.columnconfigure(0, weight=1)
        bot.rowconfigure(0, weight=1)
        bot.rowconfigure(1, weight=0)

        # Table card
        tbl_card = tk.Frame(bot, bg=C["card"],
                            highlightthickness=1, highlightbackground=C["border"])
        tbl_card.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
        tbl_card.rowconfigure(1, weight=1)
        tbl_card.columnconfigure(0, weight=1)

        thdr = tk.Frame(tbl_card, bg="#f0fdf4")
        thdr.grid(row=0, column=0, sticky="ew")
        tk.Frame(thdr, bg=C["green"], width=4).pack(side="left", fill="y")
        tk.Label(thdr, text="  Service History", bg="#f0fdf4",
                 fg=C["text"], font=F["h2"]).pack(side="left", padx=8, pady=7)
        self._vr_count_lbl = tk.Label(thdr, text="", bg="#f0fdf4",
                                       fg=C["text3"], font=F["micro"])
        self._vr_count_lbl.pack(side="right", padx=12)
        self._vr_range_lbl = tk.Label(thdr, text="", bg="#f0fdf4",
                                       fg=C["blue"], font=F["micro"])
        self._vr_range_lbl.pack(side="right", padx=4)

        tv_wrap = tk.Frame(tbl_card, bg=C["card"])
        tv_wrap.grid(row=1, column=0, sticky="nsew")
        tv_wrap.rowconfigure(0, weight=1)
        tv_wrap.columnconfigure(0, weight=1)

        cols   = ["S.No", "Service Type", "Date", "Brand", "Vendor", "Size/Cap", "Amount (Rs.)"]
        widths = [45, 240, 100, 100, 110, 90, 110]
        self.vr_tv = self._tree(tv_wrap, "VR", cols, widths)

        # Footer: total + PDF
        footer = tk.Frame(bot, bg=C["card"],
                          highlightthickness=1, highlightbackground=C["border"])
        footer.grid(row=1, column=0, sticky="ew")
        footer.columnconfigure(1, weight=1)

        tk.Frame(footer, bg=C["green"], width=4).grid(row=0, column=0, sticky="ns")

        total_f = tk.Frame(footer, bg=C["card"])
        total_f.grid(row=0, column=1, sticky="w", padx=16, pady=10)
        tk.Label(total_f, text="TOTAL MAINTENANCE COST", bg=C["card"],
                 fg=C["text3"], font=F["label"]).pack(anchor="w")
        self._vr_total_lbl = tk.Label(total_f, text="Rs. 0.00",
                                       bg=C["card"], fg=C["green"],
                                       font=("Segoe UI", 18, "bold"))
        self._vr_total_lbl.pack(anchor="w")

        Btn(footer, "⬇  Download PDF", self._vr_pdf,
            bg=C["purple"]).grid(row=0, column=2, padx=16, pady=10)

        self._vr_data = {}

    def _vr_search(self):
        vno = self.vr_ent.get().strip()
        if not vno:
            messagebox.showwarning("AKDDR TRUST", "Enter a Vehicle Number first.")
            return

        from_str = self.vr_from.get().strip()
        to_str   = self.vr_to.get().strip()

        # Parse dates — format DD-MM-YYYY
        def parse_date(s):
            for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
                try: return datetime.strptime(s, fmt)
                except ValueError: pass
            return None

        from_dt = parse_date(from_str) if from_str else None
        to_dt   = parse_date(to_str)   if to_str   else None

        if from_str and not from_dt:
            messagebox.showwarning("AKDDR TRUST", "Invalid From Date. Use DD-MM-YYYY"); return
        if to_str and not to_dt:
            messagebox.showwarning("AKDDR TRUST", "Invalid To Date. Use DD-MM-YYYY"); return
        if from_dt and to_dt and from_dt > to_dt:
            messagebox.showwarning("AKDDR TRUST", "From Date must be before To Date"); return

        # Fetch bus info
        bus = db_read("SELECT v_no,make,seating,steering,year_p,chasis,engine,"
                      "permit_valid,insurance_valid,bus_value,ins_cover,fc_valid "
                      "FROM bus_history WHERE v_no=?", (vno,))
        if bus:
            r = bus[0]
            self._vr_bus_strip.config(
                text=f"  🚌  {r[0]}  |  Make: {r[1]}  |  Seating: {r[2]}  |  "
                     f"Steering: {r[3]}  |  Year: {r[4]}  |  Chasis: {r[5]}  |  "
                     f"Engine: {r[6]}  |  Permit: {r[7]}  |  Insurance: {r[8]}  |  FC: {r[11]}",
                fg=C["green"], bg=C["card2"])
        else:
            self._vr_bus_strip.config(
                text=f"  ⚠  Vehicle '{vno}' not found in Bus History — showing maintenance only",
                fg=C["amber"], bg=C["card2"])

        # Fetch all maintenance for this vehicle
        all_rows = db_read("SELECT id,service_type,date,brand,vendor,size_cap,amount "
                           "FROM maintenance WHERE v_no=? ORDER BY date", (vno,))

        # Filter by date range
        def row_date(r):
            return parse_date(r[2]) if r[2] else None

        filtered = []
        for r in all_rows:
            rd = row_date(r)
            if from_dt and rd and rd < from_dt: continue
            if to_dt   and rd and rd > to_dt:   continue
            filtered.append(r)

        # Fill table with S.No
        for i in self.vr_tv.get_children(): self.vr_tv.delete(i)
        total = 0.0
        for n, r in enumerate(filtered):
            display = (n+1, r[1], r[2], r[3], r[4], r[5], r[6])
            self.vr_tv.insert("", "end", values=display,
                               tags=("a" if n % 2 == 0 else "b",))
            try: total += float(r[6])
            except (ValueError, TypeError): pass

        # Update labels
        self._vr_count_lbl.config(text=f"{len(filtered)} record(s)")
        self._vr_total_lbl.config(text=f"Rs. {total:,.2f}")

        # Date range label
        if from_dt or to_dt:
            rng = f"  {from_str or 'Start'}  →  {to_str or 'Today'}"
            self._vr_range_lbl.config(text=rng)
        else:
            self._vr_range_lbl.config(text="  All dates")

        if not filtered:
            messagebox.showinfo("AKDDR TRUST",
                f"No records found for Vehicle: {vno}" +
                (f"\nDate range: {from_str} to {to_str}" if from_str or to_str else ""))

        self._vr_data = {
            "vno": vno, "bus": bus[0] if bus else None,
            "rows": filtered, "total": total,
            "from": from_str, "to": to_str
        }

        # Show health score badge in bus strip
        try:
            if bus:
                sd = self._calculate_health(bus[0])
                score_text = (f"   |   ❤ Health: {sd['score']}/100  "
                              f"({sd['status']})")
                current = self._vr_bus_strip.cget("text")
                self._vr_bus_strip.config(
                    text=current + score_text)
        except Exception:
            pass

    def _vr_clear(self):
        self.vr_ent.delete(0, tk.END)
        self.vr_from.delete(0, tk.END)
        self.vr_to.delete(0, tk.END)
        for i in self.vr_tv.get_children(): self.vr_tv.delete(i)
        self._vr_bus_strip.config(
            text="  Enter Vehicle Number and click Search",
            fg=C["text3"], bg=C["card2"])
        self._vr_total_lbl.config(text="Rs. 0.00")
        self._vr_count_lbl.config(text="")
        self._vr_range_lbl.config(text="")
        self._vr_data = {}

    def _vr_pdf(self):
        if not hasattr(self, "_vr_data") or not self._vr_data:
            messagebox.showwarning("AKDDR TRUST", "Search a vehicle first."); return
        d      = self._vr_data
        vno    = d["vno"]
        rows   = d["rows"]
        total  = d["total"]
        bus    = d["bus"]
        from_s = d.get("from", "") or "All"
        to_s   = d.get("to",   "") or "All"
        try:
            self._generate_audit_pdf(vno, rows, total, bus, from_s, to_s)
        except Exception as e:
            import traceback
            messagebox.showerror("PDF Error", f"Error generating PDF:\n\n{traceback.format_exc()}")

    def _generate_audit_pdf(self, vno, rows, total, bus, from_s, to_s):
        from collections import Counter
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
        today  = datetime.now()
        fname  = f"AuditReport_{vno}_{today.strftime('%Y%m%d_%H%M%S')}.pdf"
        fpath  = os.path.join(os.getcwd(), fname)
        W      = 17 * cm

        doc = SimpleDocTemplate(fpath, pagesize=A4,
                                rightMargin=2*cm, leftMargin=2*cm,
                                topMargin=2*cm, bottomMargin=2*cm)
        story = []

        def ps(n, sz, bold=False, col="#1e293b", align=TA_CENTER, sa=4):
            return ParagraphStyle(n, fontSize=sz,
                fontName="Helvetica-Bold" if bold else "Helvetica",
                textColor=colors.HexColor(col),
                alignment=align, spaceAfter=sa, leading=sz*1.4)

        def sec_hdr(title, col="#7c3aed"):
            t = Table([[Paragraph(f"  {title}", ps("sh",10,True,"#ffffff",TA_LEFT,0))]],
                      colWidths=[W])
            t.setStyle(TableStyle([
                ("BACKGROUND",(0,0),(-1,-1),colors.HexColor(col)),
                ("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7),
                ("LEFTPADDING",(0,0),(-1,-1),10)]))
            return t

        def kv_tbl(data):
            t = Table(data, colWidths=[5*cm,12*cm])
            t.setStyle(TableStyle([
                ("FONTSIZE",(0,0),(-1,-1),9),
                ("FONTNAME",(0,0),(0,-1),"Helvetica-Bold"),
                ("TEXTCOLOR",(0,0),(0,-1),colors.HexColor("#7c3aed")),
                ("ROWBACKGROUNDS",(0,0),(-1,-1),
                 [colors.HexColor("#f8fafc"),colors.HexColor("#ffffff")]),
                ("GRID",(0,0),(-1,-1),0.3,colors.HexColor("#e2e8f0")),
                ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
                ("LEFTPADDING",(0,0),(-1,-1),8)]))
            return t

        # 1. HEADER
        story += [
            Paragraph("AKDDR TRUST", ps("org",20,True,"#7c3aed",TA_CENTER,2)),
            Paragraph("Vehicle Maintenance Audit Report",
                      ps("title",14,True,"#1e293b",TA_CENTER,4)),
            Table([[""]], colWidths=[W],
                  style=[("LINEABOVE",(0,0),(-1,0),2,colors.HexColor("#7c3aed"))]),
            Spacer(1,0.2*cm),
        ]
        meta = Table([
            ["Report Date", today.strftime("%d %B %Y  %H:%M"), "Generated By", self.username],
            ["Vehicle No",  vno, "Period", f"{from_s}  to  {to_s}"],
        ], colWidths=[3.5*cm,5*cm,3.5*cm,5*cm])
        meta.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,-1),colors.HexColor("#f5f3ff")),
            ("FONTNAME",(0,0),(0,-1),"Helvetica-Bold"),("FONTNAME",(2,0),(2,-1),"Helvetica-Bold"),
            ("TEXTCOLOR",(0,0),(0,-1),colors.HexColor("#7c3aed")),
            ("TEXTCOLOR",(2,0),(2,-1),colors.HexColor("#7c3aed")),
            ("FONTSIZE",(0,0),(-1,-1),9),
            ("GRID",(0,0),(-1,-1),0.3,colors.HexColor("#e2e8f0")),
            ("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6),
            ("LEFTPADDING",(0,0),(-1,-1),8)]))
        story += [meta, Spacer(1,0.4*cm)]

        # 2. VEHICLE DETAILS
        story.append(sec_hdr("2.  VEHICLE DETAILS", "#3b82f6"))
        story.append(Spacer(1,0.15*cm))
        if bus:
            def doc_status(val):
                if not val or not val.strip(): return "Not recorded", "#94a3b8"
                for fmt in ("%d-%m-%Y","%d/%m/%Y","%Y-%m-%d"):
                    try:
                        diff = (datetime.strptime(val.strip(),fmt) - today).days
                        if diff < 0:   return f"EXPIRED ({abs(diff)}d ago)", "#f43f5e"
                        elif diff<=30: return f"Expires in {diff}d", "#f59e0b"
                        else:          return f"Valid till {val}", "#10b981"
                    except ValueError: pass
                return val, "#1e293b"
            p_s,p_c = doc_status(bus[7])
            i_s,i_c = doc_status(bus[8])
            f_s,f_c = doc_status(bus[11])
            veh = Table([
                ["Vehicle No", bus[0] or "-", "Make / Model", bus[1] or "-"],
                ["Year of Purchase", bus[4] or "-", "Seating Capacity", bus[2] or "-"],
                ["Chasis No", bus[5] or "-", "Engine No", bus[6] or "-"],
                ["Permit Valid Till", Paragraph(p_s,ps("pv",9,True,p_c,TA_LEFT,0)),
                 "Insurance Valid Till", Paragraph(i_s,ps("iv",9,True,i_c,TA_LEFT,0))],
                ["FC Valid Till", Paragraph(f_s,ps("fv",9,True,f_c,TA_LEFT,0)),
                 "Current Bus Value",
                 f"Rs.{float(bus[9]):,.0f}" if bus[9] else "-"],
            ], colWidths=[4*cm,5*cm,4*cm,5*cm])
            veh.setStyle(TableStyle([
                ("BACKGROUND",(0,0),(0,-1),colors.HexColor("#eff6ff")),
                ("BACKGROUND",(2,0),(2,-1),colors.HexColor("#eff6ff")),
                ("TEXTCOLOR",(0,0),(0,-1),colors.HexColor("#3b82f6")),
                ("TEXTCOLOR",(2,0),(2,-1),colors.HexColor("#3b82f6")),
                ("FONTNAME",(0,0),(0,-1),"Helvetica-Bold"),
                ("FONTNAME",(2,0),(2,-1),"Helvetica-Bold"),
                ("FONTSIZE",(0,0),(-1,-1),9),
                ("ROWBACKGROUNDS",(0,0),(-1,-1),
                 [colors.HexColor("#f8fafc"),colors.HexColor("#ffffff")]),
                ("GRID",(0,0),(-1,-1),0.3,colors.HexColor("#e2e8f0")),
                ("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6),
                ("LEFTPADDING",(0,0),(-1,-1),8),("VALIGN",(0,0),(-1,-1),"MIDDLE")]))
            story += [veh, Spacer(1,0.4*cm)]

        # 3. AUDIT SUMMARY
        story.append(sec_hdr("3.  AUDIT SUMMARY", "#7c3aed"))
        story.append(Spacer(1,0.15*cm))
        svc_count = len(rows)
        avg_cost  = total / svc_count if svc_count > 0 else 0
        svc_types = Counter(r[1] for r in rows if r[1])
        top_svc   = svc_types.most_common(1)[0] if svc_types else ("-", 0)
        months_set = set()
        for r in rows:
            if r[2]:
                for fmt in ("%d-%m-%Y","%d/%m/%Y","%Y-%m-%d"):
                    try:
                        d2 = datetime.strptime(r[2], fmt)
                        months_set.add(f"{d2.year}-{d2.month:02d}"); break
                    except ValueError: pass
        freq_str = f"{svc_count} services across {len(months_set)} month(s)"
        bus_row = db_read("SELECT v_no,make,seating,steering,year_p,chasis,engine,"
                          "permit_valid,insurance_valid,bus_value,ins_cover,fc_valid "
                          "FROM bus_history WHERE v_no=?", (vno,))
        sd = None
        if bus_row:
            sd = self._calculate_health(bus_row[0])
            hs_col = {"Good":"#10b981","Average":"#f59e0b","Poor":"#f43f5e"}.get(sd["status"],"#64748b")
            hs_str = f"{sd['score']}/100  -  {sd['status']}"
        else:
            hs_col, hs_str = "#64748b", "N/A"
        summary_data = [
            ["Total Maintenance Cost",    f"Rs. {total:,.2f}"],
            ["Average Cost per Service",  f"Rs. {avg_cost:,.2f}"],
            ["Total Number of Services",  str(svc_count)],
            ["Most Frequent Service Type",f"{top_svc[0]}  ({top_svc[1]} times)"],
            ["Maintenance Frequency",     freq_str],
            ["Overall Health Score",
             Paragraph(hs_str, ps("hs",10,True,hs_col,TA_LEFT,0))],
        ]
        story += [kv_tbl(summary_data), Spacer(1,0.4*cm)]

        # 4. KEY FINDINGS
        story.append(sec_hdr("4.  KEY FINDINGS", "#f59e0b"))
        story.append(Spacer(1,0.15*cm))
        svc_cost = {}
        for r in rows:
            svc_cost[r[1]] = svc_cost.get(r[1], 0) + (float(r[6]) if r[6] else 0)
        top3 = sorted(svc_cost.items(), key=lambda x: -x[1])[:3]
        findings = []
        for i,(stype,cost) in enumerate(top3,1):
            findings.append([f"Top Expense #{i}", f"{stype}  -  Rs.{cost:,.0f}"])
        for stype, cnt in svc_types.most_common(3):
            if cnt >= 3:
                findings.append(["Repeated Issue", f"{stype}  repeated {cnt} times"])
        amounts = []
        for r in rows:
            try: amounts.append((r[2], float(r[6])))
            except (ValueError, TypeError): pass
        if amounts:
            avg_a = sum(a[1] for a in amounts) / len(amounts)
            for date, amt in amounts:
                if amt > avg_a * 2:
                    findings.append(["Cost Spike",
                        f"Rs.{amt:,.0f} on {date}  ({amt/avg_a:.1f}x average)"])
        if not findings:
            findings.append(["No significant findings", "All costs within normal range"])
        ft = Table(findings, colWidths=[5*cm,12*cm])
        ft.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(0,-1),colors.HexColor("#fffbeb")),
            ("TEXTCOLOR",(0,0),(0,-1),colors.HexColor("#f59e0b")),
            ("FONTNAME",(0,0),(0,-1),"Helvetica-Bold"),
            ("FONTSIZE",(0,0),(-1,-1),9),
            ("ROWBACKGROUNDS",(0,0),(-1,-1),
             [colors.HexColor("#fffbeb"),colors.HexColor("#ffffff")]),
            ("GRID",(0,0),(-1,-1),0.3,colors.HexColor("#e2e8f0")),
            ("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6),
            ("LEFTPADDING",(0,0),(-1,-1),8)]))
        story += [ft, Spacer(1,0.4*cm)]

        # 5. DECISION
        story.append(sec_hdr("5.  DECISION", "#f43f5e"))
        story.append(Spacer(1,0.15*cm))
        if sd:
            dec_data = self._decision_logic(sd)
            dec_hex  = {"CONTINUE":"#10b981","EVALUATE":"#f59e0b",
                        "REPLACE":"#f43f5e"}.get(dec_data["decision"],"#7c3aed")
            dec_tbl = Table([[
                Paragraph(f"RECOMMENDATION:  {dec_data['decision']}",
                          ps("dec",13,True,"#ffffff",TA_LEFT,0)),
                Paragraph(f"Score: {sd['score']}/100",
                          ps("sc",10,True,"#ffffff",TA_RIGHT,0)),
            ]], colWidths=[12*cm,5*cm])
            dec_tbl.setStyle(TableStyle([
                ("BACKGROUND",(0,0),(-1,-1),colors.HexColor(dec_hex)),
                ("TOPPADDING",(0,0),(-1,-1),10),("BOTTOMPADDING",(0,0),(-1,-1),10),
                ("LEFTPADDING",(0,0),(-1,-1),12),("VALIGN",(0,0),(-1,-1),"MIDDLE")]))
            story += [dec_tbl, Spacer(1,0.2*cm)]
            story.append(Paragraph(dec_data["summary"],
                                   ps("sum",9,False,"#1e293b",TA_LEFT,4)))
            just = []
            for r2 in dec_data["replace_reasons"][:3]:
                just.append(["Against Continue", r2])
            for r2 in dec_data["continue_reasons"][:3]:
                just.append(["For Continue", r2])
            if just:
                jt = Table(just, colWidths=[4*cm,13*cm])
                jt.setStyle(TableStyle([
                    ("FONTNAME",(0,0),(0,-1),"Helvetica-Bold"),
                    ("FONTSIZE",(0,0),(-1,-1),8),
                    ("ROWBACKGROUNDS",(0,0),(-1,-1),
                     [colors.HexColor("#f8fafc"),colors.HexColor("#ffffff")]),
                    ("GRID",(0,0),(-1,-1),0.3,colors.HexColor("#e2e8f0")),
                    ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
                    ("LEFTPADDING",(0,0),(-1,-1),8)]))
                story.append(jt)
        story.append(Spacer(1,0.4*cm))

        # 6. DETAILED SERVICE TABLE
        story.append(sec_hdr("6.  DETAILED SERVICE RECORDS", "#10b981"))
        story.append(Spacer(1,0.15*cm))
        svc_data = [["S.No","Date","Service Type","Brand","Vendor","Size/Cap","Amount (Rs.)"]]
        for n, r in enumerate(rows):
            svc_data.append([str(n+1), r[2] or "-", r[1] or "-",
                             r[3] or "-", r[4] or "-", r[5] or "-",
                             f"{float(r[6]):,.0f}" if r[6] else "0"])
        st = Table(svc_data, colWidths=[1*cm,2.5*cm,5*cm,2*cm,2.5*cm,2*cm,2*cm])
        st.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#f0fdf4")),
            ("TEXTCOLOR",(0,0),(-1,0),colors.HexColor("#10b981")),
            ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),
            ("FONTSIZE",(0,0),(-1,-1),8),
            ("ALIGN",(0,0),(-1,-1),"CENTER"),
            ("ALIGN",(2,1),(2,-1),"LEFT"),("ALIGN",(4,1),(4,-1),"LEFT"),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),
             [colors.HexColor("#ffffff"),colors.HexColor("#f8fafc")]),
            ("GRID",(0,0),(-1,-1),0.3,colors.HexColor("#e2e8f0")),
            ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
            ("LEFTPADDING",(0,0),(-1,-1),4)]))
        story.append(st)
        story.append(Spacer(1,0.2*cm))
        tot_t = Table([["",f"TOTAL MAINTENANCE COST:   Rs. {total:,.2f}"]],
                      colWidths=[10*cm,7*cm])
        tot_t.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,-1),colors.HexColor("#f0fdf4")),
            ("TEXTCOLOR",(1,0),(1,0),colors.HexColor("#10b981")),
            ("FONTNAME",(1,0),(1,0),"Helvetica-Bold"),
            ("FONTSIZE",(1,0),(1,0),11),
            ("ALIGN",(1,0),(1,0),"RIGHT"),
            ("TOPPADDING",(0,0),(-1,-1),10),("BOTTOMPADDING",(0,0),(-1,-1),10),
            ("LEFTPADDING",(0,0),(-1,-1),8),
            ("LINEABOVE",(0,0),(-1,0),1.5,colors.HexColor("#10b981"))]))
        story += [tot_t, Spacer(1,0.4*cm)]

        # 7. CONCLUSION
        story.append(sec_hdr("7.  CONCLUSION", "#7c3aed"))
        story.append(Spacer(1,0.15*cm))
        make_str = bus[1] if bus else "the vehicle"
        year_str = bus[4] if bus else ""
        if sd:
            status_word = {"Good":"satisfactory","Average":"moderate","Poor":"concerning"}.get(
                sd["status"],"moderate")
            conclusion = (
                f"Based on the maintenance audit for Vehicle {vno} "
                f"({make_str}{', '+year_str if year_str else ''}), "
                f"the overall condition is {status_word} with a health score of "
                f"{sd['score']}/100. "
                f"A total of {svc_count} service(s) recorded with cumulative expenditure "
                f"of Rs.{total:,.2f}. "
            )
            if top_svc[1] >= 3:
                conclusion += (f"The most recurring service is '{top_svc[0]}' "
                               f"({top_svc[1]} times), warranting further investigation. ")
            conclusion += (f"Final recommendation: {dec_data['decision']}. "
                           f"Regular preventive maintenance is advised.")
        else:
            conclusion = (f"Vehicle {vno} has {svc_count} maintenance record(s) "
                          f"with total cost Rs.{total:,.2f}. "
                          f"Regular maintenance scheduling is recommended.")
        story.append(Paragraph(conclusion, ps("conc",9,False,"#1e293b",TA_LEFT,6)))
        story.append(Spacer(1,0.5*cm))

        # FOOTER
        story.append(Table([[""]], colWidths=[W],
                           style=[("LINEABOVE",(0,0),(-1,0),1,colors.HexColor("#e2e8f0"))]))
        story.append(Spacer(1,0.15*cm))
        story.append(Paragraph(
            f"AKDDR TRUST  |  Vehicle Maintenance Audit Report  |  "
            f"Vehicle: {vno}  |  {today.strftime('%d %B %Y  %H:%M')}  |  "
            f"Audited by: {self.username}  |  CONFIDENTIAL",
            ps("ft",7,False,"#94a3b8",TA_CENTER,0)))

        doc.build(story)
        try:
            if sys.platform == "win32": os.startfile(fpath)
            elif sys.platform == "darwin": subprocess.call(["open", fpath])
            else: subprocess.call(["xdg-open", fpath])
        except Exception: pass
        messagebox.showinfo("Audit Report Saved", f"PDF saved:\n{fpath}")


    def _refresh_all(self):
        self._view_all()
        self._view_maint()
        self._view_run()
        self._refresh_alert_badge()

    # ══════════════════════════════════════════════════
    #  ALERTS TAB
    # ══════════════════════════════════════════════════
    def _build_alerts_tab(self):
        t = self.tab6
        t.columnconfigure(0, weight=1)
        t.rowconfigure(1, weight=1)

        top = tk.Frame(t, bg=C["root"])
        top.grid(row=0, column=0, sticky="ew")
        self._page_header(top, "🔔", "Alerts & Anomalies",
                          "Document expiry warnings + smart anomaly detection", C["rose"])

        # Toggle bar
        toggle = tk.Frame(top, bg=C["card"],
                          highlightthickness=1, highlightbackground=C["border"])
        toggle.pack(fill="x", pady=(0, 6))
        tf = tk.Frame(toggle, bg=C["card"])
        tf.pack(fill="x", padx=14, pady=8)

        self._alert_mode = tk.StringVar(value="docs")
        self._btn_docs = Btn(tf, "📄  Document Alerts",
                              lambda: self._set_alert_mode("docs"),
                              bg=C["rose"], fg="white")
        self._btn_docs.pack(side="left", padx=(0, 8))
        self._btn_anomaly = Btn(tf, "🔍  Smart Anomalies",
                                 lambda: self._set_alert_mode("anomaly"),
                                 bg=C["card"], fg=C["rose"])
        self._btn_anomaly.config(highlightthickness=1,
                                  highlightbackground=C["rose"])
        self._btn_anomaly.pack(side="left", padx=(0, 16))
        Btn(tf, "🔄  Refresh", self._load_current_alerts,
            bg=C["card"], fg=C["text2"]).pack(side="left")
        self._alert_info = tk.Label(tf, text="", bg=C["card"],
                                     fg=C["text3"], font=F["micro"])
        self._alert_info.pack(side="left", padx=12)

        self._alert_summary = tk.Frame(top, bg=C["root"])
        self._alert_summary.pack(fill="x", pady=(0, 6))

        bot = tk.Frame(t, bg=C["root"])
        bot.grid(row=1, column=0, sticky="nsew")
        bot.columnconfigure(0, weight=1)
        bot.rowconfigure(0, weight=1)

        canvas = tk.Canvas(bot, bg=C["root"], highlightthickness=0)
        sb2 = ttk.Scrollbar(bot, orient="vertical", command=canvas.yview)
        self._alerts_inner = tk.Frame(canvas, bg=C["root"])
        self._alerts_inner.bind("<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self._alerts_inner, anchor="nw")
        canvas.configure(yscrollcommand=sb2.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb2.pack(side="right", fill="y")
        self._load_alerts()

    def _set_alert_mode(self, mode):
        self._alert_mode.set(mode)
        if mode == "docs":
            self._btn_docs.config(bg=C["rose"], fg="white")
            self._btn_anomaly.config(bg=C["card"], fg=C["rose"])
            self._load_alerts()
        else:
            self._btn_anomaly.config(bg=C["rose"], fg="white")
            self._btn_docs.config(bg=C["card"], fg=C["rose"])
            self._load_anomalies()

    def _load_current_alerts(self):
        if self._alert_mode.get() == "anomaly":
            self._load_anomalies()
        else:
            self._load_alerts()

    def _load_alerts(self):
        alerts = check_alerts()
        for w in self._alerts_inner.winfo_children(): w.destroy()
        for w in self._alert_summary.winfo_children(): w.destroy()

        danger  = [a for a in alerts if a["level"] == "danger"]
        warning = [a for a in alerts if a["level"] == "warning"]
        info    = [a for a in alerts if a["level"] == "info"]

        sf = tk.Frame(self._alert_summary, bg=C["card"])
        sf.pack(fill="x", padx=16, pady=10)
        for count, label, color in [
            (len(danger),  "Expired",        C["rose"]),
            (len(warning), "Due <= 30 days", C["amber"]),
            (len(info),    "Due <= 60 days", C["blue"]),
        ]:
            chip = tk.Frame(sf, bg=color)
            chip.pack(side="left", padx=(0, 12))
            tk.Label(chip, text=f"  {count}  ", bg=color, fg="white",
                     font=("Segoe UI", 16, "bold")).pack(side="left")
            tk.Label(chip, text=f" {label}  ", bg=color, fg="white",
                     font=F["small"]).pack(side="left")

        self._alert_info.config(
            text=f"Last checked: {datetime.now().strftime('%d %b %Y  %H:%M:%S')}")

        if not alerts:
            tk.Label(self._alerts_inner,
                     text="All documents are valid. No alerts.",
                     bg=C["root"], fg=C["green"],
                     font=("Segoe UI", 12, "bold")).pack(pady=40)
            self._refresh_alert_badge()
            return

        level_meta = {
            "danger":  (C["rose"],  "#fff5f5", "EXPIRED"),
            "warning": (C["amber"], "#fffbeb", "WARNING"),
            "info":    (C["blue"],  "#eff6ff", "INFO"),
        }
        for a in sorted(alerts,
                        key=lambda x: ["danger","warning","info"].index(x["level"])):
            col, bg, tag = level_meta[a["level"]]
            cf = tk.Frame(self._alerts_inner, bg=bg,
                          highlightthickness=1, highlightbackground=col)
            cf.pack(fill="x", padx=8, pady=4)
            tk.Frame(cf, bg=col, width=5).pack(side="left", fill="y")
            inner = tk.Frame(cf, bg=bg)
            inner.pack(side="left", fill="both", expand=True, padx=12, pady=10)
            row = tk.Frame(inner, bg=bg)
            row.pack(fill="x")
            tk.Label(row, text=f"[{tag}]  {a['msg']}",
                     bg=bg, fg=col,
                     font=("Segoe UI", 10, "bold")).pack(side="left")
            tk.Label(row, text=f"  Bus: {a['bus']}  ",
                     bg=col, fg="white", font=F["micro"]).pack(side="right")

        self._refresh_alert_badge()

    def _load_anomalies(self):
        for w in self._alerts_inner.winfo_children(): w.destroy()
        for w in self._alert_summary.winfo_children(): w.destroy()

        anomalies = check_anomalies()

        critical = [a for a in anomalies if a["severity"] == "CRITICAL"]
        warning  = [a for a in anomalies if a["severity"] == "WARNING"]
        info     = [a for a in anomalies if a["severity"] == "INFO"]

        # Summary chips
        sf = tk.Frame(self._alert_summary, bg=C["root"])
        sf.pack(fill="x", padx=4, pady=6)
        for count, label, color in [
            (len(critical), "CRITICAL", C["rose"]),
            (len(warning),  "WARNING",  C["amber"]),
            (len(info),     "INFO",     C["blue"]),
            (len(anomalies),"Total",    C["text2"]),
        ]:
            chip = tk.Frame(sf, bg=color)
            chip.pack(side="left", padx=(0, 10))
            tk.Label(chip, text=f"  {count}  ", bg=color, fg="white",
                     font=("Segoe UI", 15, "bold")).pack(side="left")
            tk.Label(chip, text=f" {label}  ", bg=color, fg="white",
                     font=F["small"]).pack(side="left")

        self._alert_info.config(
            text=f"Anomaly scan: {datetime.now().strftime('%d %b %Y  %H:%M:%S')}")

        if not anomalies:
            tk.Label(self._alerts_inner,
                     text="No anomalies detected. Fleet data looks clean.",
                     bg=C["root"], fg=C["green"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return

        sev_meta = {
            "CRITICAL": (C["rose"],  "#fff5f5"),
            "WARNING":  (C["amber"], "#fffbeb"),
            "INFO":     (C["blue"],  "#eff6ff"),
        }
        cat_icons = {
            "Unusual Spending": "💰",
            "Frequent Repairs": "🔧",
            "Low Mileage":      "⛽",
            "Data Anomaly":     "⚠",
        }

        # Group by category
        categories = {}
        for a in anomalies:
            categories.setdefault(a["category"], []).append(a)

        for cat, items in categories.items():
            icon = cat_icons.get(cat, "•")
            # Category header
            cat_hdr = tk.Frame(self._alerts_inner, bg=C["card2"],
                               highlightthickness=1, highlightbackground=C["border"])
            cat_hdr.pack(fill="x", padx=8, pady=(8, 2))
            tk.Label(cat_hdr, text=f"  {icon}  {cat.upper()}  ({len(items)})",
                     bg=C["card2"], fg=C["text"],
                     font=("Segoe UI", 9, "bold")).pack(side="left", padx=8, pady=6)

            for a in items:
                col, bg = sev_meta[a["severity"]]
                cf = tk.Frame(self._alerts_inner, bg=bg,
                              highlightthickness=1, highlightbackground=col)
                cf.pack(fill="x", padx=16, pady=2)
                tk.Frame(cf, bg=col, width=5).pack(side="left", fill="y")
                body = tk.Frame(cf, bg=bg)
                body.pack(side="left", fill="both", expand=True, padx=12, pady=8)

                # Top row
                top_r = tk.Frame(body, bg=bg)
                top_r.pack(fill="x")
                # Severity badge
                tk.Label(top_r, text=f"  {a['severity']}  ",
                         bg=col, fg="white",
                         font=("Segoe UI", 7, "bold")).pack(side="left")
                tk.Label(top_r, text=f"  {a['msg']}",
                         bg=bg, fg=C["text"],
                         font=("Segoe UI", 9, "bold")).pack(side="left")
                tk.Label(top_r, text=f"  Bus: {a['bus']}  ",
                         bg=col, fg="white",
                         font=F["micro"]).pack(side="right")
                # Detail
                if a.get("detail"):
                    tk.Label(body, text=f"  {a['detail']}",
                             bg=bg, fg=C["text3"],
                             font=F["micro"]).pack(anchor="w", pady=(2, 0))

    def _refresh_alert_badge(self):
        try:
            alerts = check_alerts()
            danger = sum(1 for a in alerts if a["level"] == "danger")
            total  = len(alerts)
            if danger > 0:
                self._alert_btn_var.set(f"Alerts  ({total} !!)")
                self._alert_btn.config(fg=C["rose"])
            elif total > 0:
                self._alert_btn_var.set(f"Alerts  ({total})")
                self._alert_btn.config(fg=C["amber"])
            else:
                self._alert_btn_var.set("Alerts  (0)")
                self._alert_btn.config(fg=C["text3"])
        except Exception:
            pass

    def _show_alerts_tab(self):
        self._switch(5)
        self._load_alerts()

    # ══════════════════════════════════════════════════
    #  ACTIVITY LOG TAB
    # ══════════════════════════════════════════════════
    def _build_log_tab(self):
        t = self.tab7
        t.columnconfigure(0, weight=1)
        t.rowconfigure(1, weight=1)

        top = tk.Frame(t, bg=C["root"])
        top.grid(row=0, column=0, sticky="ew")
        self._page_header(top, "📜", "Activity Log",
                          "Track all user actions in the system", C["text2"])

        # Filter bar
        fbar = tk.Frame(top, bg=C["card"],
                        highlightthickness=1, highlightbackground=C["border"])
        fbar.pack(fill="x", pady=(0, 6))
        ff = tk.Frame(fbar, bg=C["card"])
        ff.pack(fill="x", padx=14, pady=8)

        tk.Label(ff, text="Filter by User:", bg=C["card"],
                 fg=C["text3"], font=F["label"]).pack(side="left")
        self._log_user_ent = Field(ff, width=16)
        self._log_user_ent.pack(side="left", padx=(6, 16), ipady=4)

        tk.Label(ff, text="Action:", bg=C["card"],
                 fg=C["text3"], font=F["label"]).pack(side="left")
        self._log_action_var = tk.StringVar(value="ALL")
        action_cb = ttk.Combobox(ff, textvariable=self._log_action_var,
                                  values=["ALL","LOGIN","SAVE_BUS",
                                          "SAVE_MAINTENANCE","SAVE_TRIP",
                                          "BACKUP","RESTORE"],
                                  width=18, state="readonly", font=F["body"])
        action_cb.pack(side="left", padx=(6, 16))

        Btn(ff, "🔍  Filter", self._load_log, bg=C["purple"]).pack(side="left", padx=(0,8))
        Btn(ff, "↻  All",    lambda: (self._log_user_ent.delete(0,tk.END),
                                       self._log_action_var.set("ALL"),
                                       self._load_log()),
            bg=C["card"], fg=C["text2"]).pack(side="left", padx=(0,8))
        Btn(ff, "🛡  Audit",  self._run_log_audit,
            bg=C["rose"], fg="white").pack(side="left")

        self._log_count = tk.Label(ff, text="", bg=C["card"],
                                    fg=C["text3"], font=F["micro"])
        self._log_count.pack(side="right")

        # Table
        bot = tk.Frame(t, bg=C["root"])
        bot.grid(row=1, column=0, sticky="nsew")
        bot.columnconfigure(0, weight=1)
        bot.rowconfigure(0, weight=1)

        cols   = ["ID", "User", "Action", "Detail", "Timestamp"]
        widths = [50, 100, 140, 400, 160]
        self.log_tv = self._tree(bot, "LOG", cols, widths)

        # Style for log treeview
        s = ttk.Style()
        s.configure("LOG.TV", background=C["row_a"], foreground=C["text"],
                    fieldbackground=C["row_a"], rowheight=28,
                    font=F["small"], borderwidth=0)
        s.configure("LOG.TV.Heading", background=C["card2"],
                    foreground=C["text2"], font=F["label"],
                    relief="flat", padding=8)
        s.map("LOG.TV", background=[("selected", C["sel"])],
              foreground=[("selected", C["purple"])])
        s.layout("LOG.TV", [("Treeview.treearea", {"sticky": "nswe"})])
        self.log_tv.configure(style="LOG.TV")

        self._load_log()

    def _load_log(self):
        user   = self._log_user_ent.get().strip()
        action = self._log_action_var.get()

        q = "SELECT id,username,action,detail,timestamp FROM activity_log"
        params = []
        conditions = []
        if user:
            conditions.append("LOWER(username) LIKE ?")
            params.append(f"%{user.lower()}%")
        if action != "ALL":
            conditions.append("action=?")
            params.append(action)
        if conditions:
            q += " WHERE " + " AND ".join(conditions)
        q += " ORDER BY id DESC LIMIT 500"

        rows = db_read(q, params)
        self._fill_tree(self.log_tv, rows)
        self._log_count.config(text=f"{len(rows)} record(s)")

    def _build_dashboard(self):
        t = self.tab1
        t.columnconfigure(0, weight=1)
        t.rowconfigure(1, weight=1)

        top = tk.Frame(t, bg=C["root"])
        top.grid(row=0, column=0, sticky="ew")
        self._page_header(top, "📊", "Dashboard",
                          "Fleet analytics and key metrics at a glance", C["purple"])

        # KPI cards row
        kpi_frame = tk.Frame(top, bg=C["root"])
        kpi_frame.pack(fill="x", pady=(0, 8))
        kpi_frame.columnconfigure((0,1,2,3), weight=1)

        self._kpi_vars = {}
        kpis = [
            ("total_buses",   "Total Buses",       C["purple"], "🚌"),
            ("total_services","Total Services",     C["blue"],   "🔧"),
            ("total_trips",   "Total Trips",        C["amber"],  "⛽"),
            ("total_cost",    "Total Maint. Cost",  C["green"],  "💰"),
        ]
        for i, (key, label, color, icon) in enumerate(kpis):
            card_f = tk.Frame(kpi_frame, bg=C["card"],
                              highlightthickness=1, highlightbackground=C["border"])
            card_f.grid(row=0, column=i, padx=(0 if i==0 else 6, 0), sticky="ew")
            tk.Frame(card_f, bg=color, height=3).pack(fill="x")
            inner = tk.Frame(card_f, bg=C["card"])
            inner.pack(fill="both", padx=16, pady=12)
            tk.Label(inner, text=icon, bg=C["card"], fg=color,
                     font=("Segoe UI", 18)).pack(anchor="w")
            var = tk.StringVar(value="—")
            self._kpi_vars[key] = var
            tk.Label(inner, textvariable=var, bg=C["card"], fg=color,
                     font=("Segoe UI", 22, "bold")).pack(anchor="w")
            tk.Label(inner, text=label, bg=C["card"], fg=C["text3"],
                     font=F["label"]).pack(anchor="w")

        # Refresh button
        br = tk.Frame(top, bg=C["root"])
        br.pack(fill="x", pady=(0, 6))
        Btn(br, "🔄  Refresh Dashboard", self._refresh_dashboard,
            bg=C["purple"]).pack(side="left")
        Btn(br, "📊  Compare Periods", self._show_period_comparison,
            bg=C["card"], fg=C["purple"]).pack(side="left", padx=(8, 0))
        Btn(br, "🧠  Full Report", self._show_full_report,
            bg=C["card"], fg=C["cyan"]).pack(side="left", padx=(8, 0))
        self._dash_time = tk.Label(br, text="", bg=C["root"],
                                    fg=C["text3"], font=F["micro"])
        self._dash_time.pack(side="left", padx=12)

        # Charts area
        self._chart_frame = tk.Frame(t, bg=C["root"])
        self._chart_frame.grid(row=1, column=0, sticky="nsew")
        self._chart_frame.columnconfigure(0, weight=1)
        self._chart_frame.rowconfigure(0, weight=1)

        # Placeholder while charts load
        tk.Label(self._chart_frame,
                 text="📊  Loading charts...",
                 bg=C["root"], fg=C["text3"],
                 font=("Segoe UI", 13)).pack(expand=True)

    def _refresh_dashboard(self):
        import matplotlib
        matplotlib.use("TkAgg")
        import matplotlib.pyplot as plt
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        from matplotlib.figure import Figure

        # Update KPIs
        buses    = db_read("SELECT COUNT(*) FROM bus_history")[0][0]
        services = db_read("SELECT COUNT(*) FROM maintenance")[0][0]
        trips    = db_read("SELECT COUNT(*) FROM bus_running")[0][0]
        cost_row = db_read("SELECT SUM(CAST(amount AS REAL)) FROM maintenance")[0][0]
        total_cost = cost_row or 0.0

        self._kpi_vars["total_buses"].set(str(buses))
        self._kpi_vars["total_services"].set(str(services))
        self._kpi_vars["total_trips"].set(str(trips))
        self._kpi_vars["total_cost"].set(f"Rs.{total_cost:,.0f}")
        self._dash_time.config(
            text=f"Updated: {datetime.now().strftime('%d %b %Y  %H:%M:%S')}")

        # Clear old chart
        for w in self._chart_frame.winfo_children():
            w.destroy()

        # Build figure with 3 subplots
        fig = Figure(figsize=(14, 4.5), facecolor="#f1f5f9")
        fig.subplots_adjust(left=0.06, right=0.97, top=0.88,
                            bottom=0.22, wspace=0.35)

        ax1 = fig.add_subplot(1, 3, 1)
        ax2 = fig.add_subplot(1, 3, 2)
        ax3 = fig.add_subplot(1, 3, 3)

        PURPLE, BLUE, AMBER, GREEN = "#7c3aed","#3b82f6","#f59e0b","#10b981"

        # ── Chart 1: Top 6 vehicles by maintenance cost ──
        rows1 = db_read("""
            SELECT v_no, SUM(CAST(amount AS REAL)) as total
            FROM maintenance GROUP BY v_no
            ORDER BY total DESC LIMIT 6""")
        if rows1:
            vnos   = [r[0] for r in rows1]
            totals = [r[1] or 0 for r in rows1]
            bars = ax1.barh(vnos, totals, color=PURPLE, height=0.5)
            ax1.set_title("Top Vehicles by Cost", fontsize=9, fontweight="bold",
                          color="#1e293b", pad=8)
            ax1.set_xlabel("Amount (Rs.)", fontsize=7, color="#64748b")
            ax1.tick_params(labelsize=7)
            ax1.set_facecolor("#f8fafc")
            for bar, val in zip(bars, totals):
                ax1.text(bar.get_width() + max(totals)*0.01, bar.get_y() + bar.get_height()/2,
                         f"Rs.{val:,.0f}", va="center", fontsize=6, color="#475569")
        else:
            ax1.text(0.5, 0.5, "No data yet", ha="center", va="center",
                     transform=ax1.transAxes, color="#94a3b8", fontsize=9)
            ax1.set_title("Top Vehicles by Cost", fontsize=9, fontweight="bold",
                          color="#1e293b")

        # ── Chart 2: Service type distribution (pie) ──
        rows2 = db_read("""
            SELECT service_type, COUNT(*) as cnt
            FROM maintenance GROUP BY service_type ORDER BY cnt DESC""")
        if rows2:
            labels = [r[0][:18] for r in rows2]
            counts = [r[1] for r in rows2]
            palette = [PURPLE, BLUE, AMBER, GREEN,
                       "#f43f5e","#06b6d4","#ec4899","#8b5cf6"]
            wedges, texts, autotexts = ax2.pie(
                counts, labels=None, autopct="%1.0f%%",
                colors=palette[:len(counts)],
                startangle=90, pctdistance=0.75,
                wedgeprops={"linewidth": 1, "edgecolor": "white"})
            for at in autotexts:
                at.set_fontsize(7)
            ax2.legend(wedges, labels, loc="lower center",
                       bbox_to_anchor=(0.5, -0.28),
                       ncol=2, fontsize=6, frameon=False)
            ax2.set_title("Service Type Distribution", fontsize=9,
                          fontweight="bold", color="#1e293b", pad=8)
        else:
            ax2.text(0.5, 0.5, "No data yet", ha="center", va="center",
                     transform=ax2.transAxes, color="#94a3b8", fontsize=9)
            ax2.set_title("Service Type Distribution", fontsize=9,
                          fontweight="bold", color="#1e293b")

        # ── Chart 3: Monthly diesel usage (bar) ──
        rows3 = db_read("""
            SELECT substr(date,4,2)||'-'||substr(date,7,4) as month,
                   SUM(CAST(diesel AS REAL)) as total
            FROM bus_running
            WHERE date IS NOT NULL AND date != ''
            GROUP BY month ORDER BY substr(date,7,4)||substr(date,4,2) DESC
            LIMIT 6""")
        if rows3:
            months  = [r[0] or "?" for r in reversed(rows3)]
            diesels = [r[1] or 0   for r in reversed(rows3)]
            ax3.bar(months, diesels, color=AMBER, width=0.5)
            ax3.set_title("Monthly Diesel Usage (L)", fontsize=9,
                          fontweight="bold", color="#1e293b", pad=8)
            ax3.set_ylabel("Litres", fontsize=7, color="#64748b")
            ax3.tick_params(axis="x", rotation=30, labelsize=7)
            ax3.tick_params(axis="y", labelsize=7)
            ax3.set_facecolor("#f8fafc")
        else:
            ax3.text(0.5, 0.5, "No data yet", ha="center", va="center",
                     transform=ax3.transAxes, color="#94a3b8", fontsize=9)
            ax3.set_title("Monthly Diesel Usage (L)", fontsize=9,
                          fontweight="bold", color="#1e293b")

        for ax in [ax1, ax2, ax3]:
            for spine in ax.spines.values():
                spine.set_edgecolor("#e2e8f0")

        canvas = FigureCanvasTkAgg(fig, master=self._chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        t = self.tab8
        t.columnconfigure(0, weight=1)
        t.rowconfigure(1, weight=1)

        top = tk.Frame(t, bg=C["root"])
        top.grid(row=0, column=0, sticky="ew")
        self._page_header(top, "👥", "User Management",
                          "Add, edit and manage system users  (Admin only)", C["purple"])

        sec = self._section(top, "Add / Update User", C["purple"])
        g = tk.Frame(sec, bg=C["card"])
        g.pack(fill="x", padx=12, pady=(6, 8))

        self._u_ent = {}
        for i, (lbl, key, show) in enumerate([
            ("Username",        "uname", ""),
            ("Password",        "pwd",   "*"),
            ("Confirm Password","pwd2",  "*"),
        ]):
            tk.Label(g, text=lbl.upper(), bg=C["card"], fg=C["text3"],
                     font=F["label"]).grid(row=0, column=i*2, padx=(0,8), pady=(4,2), sticky="w")
            e = Field(g, width=18, show=show)
            e.grid(row=1, column=i*2, padx=(0,16), pady=(0,6), ipady=5, sticky="ew")
            g.columnconfigure(i*2, weight=1)
            self._u_ent[key] = e

        tk.Label(g, text="ROLE", bg=C["card"], fg=C["text3"],
                 font=F["label"]).grid(row=0, column=6, padx=(0,8), pady=(4,2), sticky="w")
        self._u_role = ttk.Combobox(g, values=["Admin","Manager","Viewer"],
                                     width=12, state="readonly", font=F["body"])
        self._u_role.set("Viewer")
        self._u_role.grid(row=1, column=6, padx=(0,16), pady=(0,6), sticky="ew")

        br = self._btn_row(sec)
        Btn(br, "Add User",    self._add_user,    bg=C["purple"]).pack(side="left", padx=(0,8))
        Btn(br, "Reset Pwd",   self._reset_pwd,   bg=C["blue"]).pack(side="left", padx=(0,8))
        Btn(br, "Delete User", self._delete_user, bg=C["rose"]).pack(side="left", padx=(0,8))
        Btn(br, "🤖  Suggest Role", self._suggest_role_popup,
            bg=C["cyan"], fg="white").pack(side="left")
        self._u_msg = tk.Label(sec, text="", bg=C["card"], fg=C["green"], font=F["small"])
        self._u_msg.pack(anchor="w", padx=12, pady=(0,8))

        bot = tk.Frame(t, bg=C["root"])
        bot.grid(row=1, column=0, sticky="nsew")
        bot.columnconfigure(0, weight=1)
        bot.rowconfigure(0, weight=1)

        # Add U style
        s = ttk.Style()
        s.configure("U.TV", background=C["row_a"], foreground=C["text"],
                    fieldbackground=C["row_a"], rowheight=28, font=F["small"], borderwidth=0)
        s.configure("U.TV.Heading", background="#f5f3ff", foreground=C["purple"],
                    font=F["label"], relief="flat", padding=8)
        s.map("U.TV", background=[("selected", C["sel"])],
              foreground=[("selected", C["purple"])])
        s.layout("U.TV", [("Treeview.treearea", {"sticky": "nswe"})])

        cols   = ["ID", "Username", "Role", "Password Hashed"]
        widths = [50, 200, 120, 120]
        self.u_tv = self._tree(bot, "U", cols, widths)
        self.u_tv.configure(style="U.TV")
        self._load_users()
        self.u_tv.bind("<<TreeviewSelect>>", self._on_user_select)

    def _load_users(self):
        rows = db_read("SELECT id,username,role,hashed FROM users ORDER BY id")
        self._fill_tree(self.u_tv, rows)

    def _on_user_select(self, event=None):
        sel = self.u_tv.selection()
        if not sel: return
        vals = self.u_tv.item(sel[0])["values"]
        self._u_ent["uname"].delete(0, tk.END)
        self._u_ent["uname"].insert(0, str(vals[1]))
        self._u_role.set(str(vals[2]))

    def _add_user(self):
        if not self.require("manage_users"): return
        uname = self._u_ent["uname"].get().strip()
        pwd   = self._u_ent["pwd"].get().strip()
        pwd2  = self._u_ent["pwd2"].get().strip()
        role  = self._u_role.get()
        if not uname or not pwd:
            self._u_msg.config(text="Username and password required.", fg=C["rose"]); return
        if pwd != pwd2:
            self._u_msg.config(text="Passwords do not match.", fg=C["rose"]); return
        if len(pwd) < 6:
            self._u_msg.config(text="Password must be at least 6 characters.", fg=C["rose"]); return
        if db_read("SELECT id FROM users WHERE username=?", (uname,)):
            self._u_msg.config(text=f"Username '{uname}' already exists.", fg=C["rose"]); return
        db_exec("INSERT INTO users (username,password,role,hashed) VALUES (?,?,?,1)",
                (uname, _hash(pwd), role))
        log_action(self.username, "ADD_USER", f"Added: {uname} ({role})")
        self._u_msg.config(text=f"User '{uname}' added.", fg=C["green"])
        self._clear(self._u_ent); self._load_users()

    def _reset_pwd(self):
        if not self.require("manage_users"): return
        uname = self._u_ent["uname"].get().strip()
        pwd   = self._u_ent["pwd"].get().strip()
        pwd2  = self._u_ent["pwd2"].get().strip()
        if not uname or not pwd:
            self._u_msg.config(text="Enter username and new password.", fg=C["rose"]); return
        if pwd != pwd2:
            self._u_msg.config(text="Passwords do not match.", fg=C["rose"]); return
        if len(pwd) < 6:
            self._u_msg.config(text="Password must be at least 6 characters.", fg=C["rose"]); return
        db_exec("UPDATE users SET password=?, hashed=1 WHERE username=?", (_hash(pwd), uname))
        log_action(self.username, "RESET_PWD", f"Reset: {uname}")
        self._u_msg.config(text=f"Password reset for '{uname}'.", fg=C["green"])
        self._clear(self._u_ent); self._load_users()

    def _delete_user(self):
        if not self.require("manage_users"): return
        uname = self._u_ent["uname"].get().strip()
        if not uname:
            self._u_msg.config(text="Select a user first.", fg=C["rose"]); return
        if uname == self.username:
            self._u_msg.config(text="Cannot delete your own account.", fg=C["rose"]); return
        if not messagebox.askyesno("Delete User", f"Delete user '{uname}'?"): return
        db_exec("DELETE FROM users WHERE username=?", (uname,))
        log_action(self.username, "DELETE_USER", f"Deleted: {uname}")
        self._u_msg.config(text=f"User '{uname}' deleted.", fg=C["green"])
        self._clear(self._u_ent); self._load_users()

    # ══════════════════════════════════════════════════
    #  USER MANAGEMENT TAB  (Admin only)
    # ══════════════════════════════════════════════════
    def _build_users_tab(self):
        t = self.tab8
        t.columnconfigure(0, weight=1)
        t.rowconfigure(1, weight=1)

        top = tk.Frame(t, bg=C["root"])
        top.grid(row=0, column=0, sticky="ew")
        self._page_header(top, "👥", "User Management",
                          "Add, edit and manage system users  (Admin only)", C["purple"])

        sec = self._section(top, "Add / Update User", C["purple"])
        g = tk.Frame(sec, bg=C["card"])
        g.pack(fill="x", padx=12, pady=(6, 8))

        self._u_ent = {}
        for i, (lbl, key, show) in enumerate([
            ("Username",         "uname", ""),
            ("Password",         "pwd",   "*"),
            ("Confirm Password", "pwd2",  "*"),
        ]):
            tk.Label(g, text=lbl.upper(), bg=C["card"], fg=C["text3"],
                     font=F["label"]).grid(row=0, column=i*2, padx=(0,8), pady=(4,2), sticky="w")
            e = Field(g, width=18, show=show)
            e.grid(row=1, column=i*2, padx=(0,16), pady=(0,6), ipady=5, sticky="ew")
            g.columnconfigure(i*2, weight=1)
            self._u_ent[key] = e

        tk.Label(g, text="ROLE", bg=C["card"], fg=C["text3"],
                 font=F["label"]).grid(row=0, column=6, padx=(0,8), pady=(4,2), sticky="w")
        self._u_role = ttk.Combobox(g, values=["Admin","Manager","Viewer"],
                                     width=12, state="readonly", font=F["body"])
        self._u_role.set("Viewer")
        self._u_role.grid(row=1, column=6, padx=(0,16), pady=(0,6), sticky="ew")

        br = self._btn_row(sec)
        Btn(br, "Add User",    self._add_user,    bg=C["purple"]).pack(side="left", padx=(0,8))
        Btn(br, "Reset Pwd",   self._reset_pwd,   bg=C["blue"]).pack(side="left", padx=(0,8))
        Btn(br, "Delete User", self._delete_user, bg=C["rose"]).pack(side="left")
        self._u_msg = tk.Label(sec, text="", bg=C["card"], fg=C["green"], font=F["small"])
        self._u_msg.pack(anchor="w", padx=12, pady=(0,8))

        bot = tk.Frame(t, bg=C["root"])
        bot.grid(row=1, column=0, sticky="nsew")
        bot.columnconfigure(0, weight=1)
        bot.rowconfigure(0, weight=1)

        s = ttk.Style()
        s.configure("U.TV", background=C["row_a"], foreground=C["text"],
                    fieldbackground=C["row_a"], rowheight=28, font=F["small"], borderwidth=0)
        s.configure("U.TV.Heading", background="#f5f3ff", foreground=C["purple"],
                    font=F["label"], relief="flat", padding=8)
        s.map("U.TV", background=[("selected", C["sel"])],
              foreground=[("selected", C["purple"])])
        s.layout("U.TV", [("Treeview.treearea", {"sticky": "nswe"})])

        cols   = ["ID", "Username", "Role", "Password Hashed"]
        widths = [50, 200, 120, 120]
        self.u_tv = self._tree(bot, "U", cols, widths)
        self.u_tv.configure(style="U.TV")
        self._load_users()
        self.u_tv.bind("<<TreeviewSelect>>", self._on_user_select)

    def _load_users(self):
        rows = db_read("SELECT id,username,role,hashed FROM users ORDER BY id")
        self._fill_tree(self.u_tv, rows)

    def _on_user_select(self, event=None):
        sel = self.u_tv.selection()
        if not sel: return
        vals = self.u_tv.item(sel[0])["values"]
        self._u_ent["uname"].delete(0, tk.END)
        self._u_ent["uname"].insert(0, str(vals[1]))
        self._u_role.set(str(vals[2]))

    def _add_user(self):
        if not self.require("manage_users"): return
        uname = self._u_ent["uname"].get().strip()
        pwd   = self._u_ent["pwd"].get().strip()
        pwd2  = self._u_ent["pwd2"].get().strip()
        role  = self._u_role.get()
        if not uname or not pwd:
            self._u_msg.config(text="Username and password required.", fg=C["rose"]); return
        if pwd != pwd2:
            self._u_msg.config(text="Passwords do not match.", fg=C["rose"]); return
        if len(pwd) < 6:
            self._u_msg.config(text="Password must be at least 6 characters.", fg=C["rose"]); return
        if db_read("SELECT id FROM users WHERE username=?", (uname,)):
            self._u_msg.config(text=f"Username '{uname}' already exists.", fg=C["rose"]); return
        db_exec("INSERT INTO users (username,password,role,hashed) VALUES (?,?,?,1)",
                (uname, _hash(pwd), role))
        log_action(self.username, "ADD_USER", f"Added: {uname} ({role})")
        self._u_msg.config(text=f"User '{uname}' added.", fg=C["green"])
        self._clear(self._u_ent); self._load_users()

    def _reset_pwd(self):
        if not self.require("manage_users"): return
        uname = self._u_ent["uname"].get().strip()
        pwd   = self._u_ent["pwd"].get().strip()
        pwd2  = self._u_ent["pwd2"].get().strip()
        if not uname or not pwd:
            self._u_msg.config(text="Enter username and new password.", fg=C["rose"]); return
        if pwd != pwd2:
            self._u_msg.config(text="Passwords do not match.", fg=C["rose"]); return
        if len(pwd) < 6:
            self._u_msg.config(text="Password must be at least 6 characters.", fg=C["rose"]); return
        db_exec("UPDATE users SET password=?, hashed=1 WHERE username=?", (_hash(pwd), uname))
        log_action(self.username, "RESET_PWD", f"Reset: {uname}")
        self._u_msg.config(text=f"Password reset for '{uname}'.", fg=C["green"])
        self._clear(self._u_ent); self._load_users()

    def _delete_user(self):
        if not self.require("manage_users"): return
        uname = self._u_ent["uname"].get().strip()
        if not uname:
            self._u_msg.config(text="Select a user first.", fg=C["rose"]); return
        if uname == self.username:
            self._u_msg.config(text="Cannot delete your own account.", fg=C["rose"]); return
        if not messagebox.askyesno("Delete User", f"Delete user '{uname}'?"): return
        db_exec("DELETE FROM users WHERE username=?", (uname,))
        log_action(self.username, "DELETE_USER", f"Deleted: {uname}")
        self._u_msg.config(text=f"User '{uname}' deleted.", fg=C["green"])
        self._clear(self._u_ent); self._load_users()

    # ══════════════════════════════════════════════════
    #  PREDICTIVE MAINTENANCE ANALYSIS TAB
    # ══════════════════════════════════════════════════
    def _build_analysis_tab(self):
        t = self.tab9
        t.columnconfigure(0, weight=1)
        t.rowconfigure(1, weight=1)

        top = tk.Frame(t, bg=C["root"])
        top.grid(row=0, column=0, sticky="ew")
        self._page_header(top, "🤖", "Fleet Analysis",
                          "Predictive maintenance risk + fuel efficiency analysis", C["cyan"])

        # Toggle buttons — Maintenance vs Fuel
        toggle = tk.Frame(top, bg=C["card"],
                          highlightthickness=1, highlightbackground=C["border"])
        toggle.pack(fill="x", pady=(0, 6))
        tf = tk.Frame(toggle, bg=C["card"])
        tf.pack(fill="x", padx=14, pady=8)

        self._ana_mode = tk.StringVar(value="maintenance")

        self._btn_maint_ana = Btn(tf, "🔧  Maintenance Risk",
                                   lambda: self._set_ana_mode("maintenance"),
                                   bg=C["cyan"], fg="white")
        self._btn_maint_ana.pack(side="left", padx=(0, 8))

        self._btn_fuel_ana = Btn(tf, "⛽  Fuel Efficiency",
                                  lambda: self._set_ana_mode("fuel"),
                                  bg=C["card"], fg=C["cyan"])
        self._btn_fuel_ana.config(highlightthickness=1,
                                   highlightbackground=C["cyan"])
        self._btn_fuel_ana.pack(side="left", padx=(0, 8))

        self._btn_summary_ana = Btn(tf, "📋  Manager Summary",
                                     lambda: self._set_ana_mode("summary"),
                                     bg=C["card"], fg=C["cyan"])
        self._btn_summary_ana.config(highlightthickness=1,
                                      highlightbackground=C["cyan"])
        self._btn_summary_ana.pack(side="left", padx=(0, 8))

        self._btn_diagnose = Btn(tf, "🩺  Diagnose Problem",
                                  lambda: self._set_ana_mode("diagnose"),
                                  bg=C["card"], fg=C["cyan"])
        self._btn_diagnose.config(highlightthickness=1,
                                   highlightbackground=C["cyan"])
        self._btn_diagnose.pack(side="left", padx=(0, 8))

        self._btn_billcheck = Btn(tf, "💰  Bill Check",
                                   lambda: self._set_ana_mode("billcheck"),
                                   bg=C["card"], fg=C["cyan"])
        self._btn_billcheck.config(highlightthickness=1,
                                    highlightbackground=C["cyan"])
        self._btn_billcheck.pack(side="left", padx=(0, 8))

        self._btn_nlquery = Btn(tf, "🔎  Ask Data",
                                 lambda: self._set_ana_mode("nlquery"),
                                 bg=C["card"], fg=C["cyan"])
        self._btn_nlquery.config(highlightthickness=1,
                                  highlightbackground=C["cyan"])
        self._btn_nlquery.pack(side="left", padx=(0, 8))

        self._btn_costredu = Btn(tf, "📉  Cost Reduction",
                                  lambda: self._set_ana_mode("costredu"),
                                  bg=C["card"], fg=C["cyan"])
        self._btn_costredu.config(highlightthickness=1,
                                   highlightbackground=C["cyan"])
        self._btn_costredu.pack(side="left", padx=(0, 8))

        self._btn_nextservice = Btn(tf, "🔮  Next Service",
                                     lambda: self._set_ana_mode("nextservice"),
                                     bg=C["card"], fg=C["cyan"])
        self._btn_nextservice.config(highlightthickness=1,
                                      highlightbackground=C["cyan"])
        self._btn_nextservice.pack(side="left", padx=(0, 8))

        self._btn_health = Btn(tf, "❤  Health Score",
                                lambda: self._set_ana_mode("health"),
                                bg=C["card"], fg=C["cyan"])
        self._btn_health.config(highlightthickness=1,
                                 highlightbackground=C["cyan"])
        self._btn_health.pack(side="left", padx=(0, 16))

        Btn(tf, "▶  Run", self._run_current_analysis,
            bg=C["green"]).pack(side="left")

        self._ana_info = tk.Label(tf,
            text="Select analysis type and click Run",
            bg=C["card"], fg=C["text3"], font=F["micro"])
        self._ana_info.pack(side="left", padx=12)

        # Diagnose input (hidden by default)
        self._diag_input_frame = tk.Frame(toggle, bg=C["card"])
        df = tk.Frame(self._diag_input_frame, bg=C["card"])
        df.pack(fill="x", padx=14, pady=(0, 8))
        tk.Label(df, text="DESCRIBE THE PROBLEM:", bg=C["card"],
                 fg=C["text3"], font=F["label"]).pack(anchor="w", pady=(0, 4))
        inp_row = tk.Frame(df, bg=C["card"])
        inp_row.pack(fill="x")
        self._diag_ent = Field(inp_row, width=50)
        self._diag_ent.pack(side="left", ipady=6, fill="x", expand=True)
        self._diag_ent.bind("<Return>", lambda e: self._run_diagnosis())
        tk.Label(df, text="e.g. engine overheating, black smoke, brake noise, battery dead",
                 bg=C["card"], fg=C["text3"], font=F["micro"]).pack(anchor="w", pady=(3, 0))

        # Bill check input (hidden by default)
        self._bill_input_frame = tk.Frame(toggle, bg=C["card"])
        bf = tk.Frame(self._bill_input_frame, bg=C["card"])
        bf.pack(fill="x", padx=14, pady=(0, 8))
        tk.Label(bf, text="ENTER BILL DETAILS TO VERIFY:",
                 bg=C["card"], fg=C["text3"], font=F["label"]).pack(anchor="w", pady=(0, 6))
        bill_row = tk.Frame(bf, bg=C["card"])
        bill_row.pack(fill="x")

        # Service type
        tk.Label(bill_row, text="Service Type", bg=C["card"],
                 fg=C["text3"], font=F["label"]).grid(row=0, column=0, sticky="w", padx=(0,8))
        self._bc_svc = ttk.Combobox(bill_row, values=SERVICE_TYPES,
                                     width=30, state="readonly", font=F["body"])
        self._bc_svc.grid(row=1, column=0, padx=(0,16), pady=(2,0), ipady=4)

        # Amount
        tk.Label(bill_row, text="Amount (Rs.)", bg=C["card"],
                 fg=C["text3"], font=F["label"]).grid(row=0, column=1, sticky="w", padx=(0,8))
        self._bc_amt = Field(bill_row, width=14)
        self._bc_amt.grid(row=1, column=1, padx=(0,16), pady=(2,0), ipady=4)

        # Vehicle No (optional)
        tk.Label(bill_row, text="Vehicle No (optional)", bg=C["card"],
                 fg=C["text3"], font=F["label"]).grid(row=0, column=2, sticky="w", padx=(0,8))
        self._bc_vno = Field(bill_row, width=14)
        self._bc_vno.grid(row=1, column=2, padx=(0,0), pady=(2,0), ipady=4)
        self._bc_amt.bind("<Return>", lambda e: self._run_bill_check())

        # NL Query input (hidden by default)
        self._nl_input_frame = tk.Frame(toggle, bg=C["card"])
        nf = tk.Frame(self._nl_input_frame, bg=C["card"])
        nf.pack(fill="x", padx=14, pady=(0, 8))
        tk.Label(nf, text="ASK A QUESTION ABOUT YOUR DATA:",
                 bg=C["card"], fg=C["text3"], font=F["label"]).pack(anchor="w", pady=(0, 4))
        nl_row = tk.Frame(nf, bg=C["card"])
        nl_row.pack(fill="x")
        self._nl_ent = Field(nl_row, width=60)
        self._nl_ent.pack(side="left", ipady=6, fill="x", expand=True)
        self._nl_ent.bind("<Return>", lambda e: self._run_nl_query())

        # Example queries
        examples = tk.Frame(nf, bg=C["card"])
        examples.pack(fill="x", pady=(4, 0))
        tk.Label(examples, text="Examples: ", bg=C["card"],
                 fg=C["text3"], font=F["micro"]).pack(side="left")
        sample_queries = [
            "show all buses",
            "total maintenance cost",
            "which bus has most services",
            "buses with tyre service",
            "trips this month",
            "highest amount service",
        ]
        for q in sample_queries:
            btn = tk.Button(examples, text=q, bg=C["card2"],
                            fg=C["blue"], font=F["micro"],
                            relief="flat", cursor="hand2", padx=6, pady=2,
                            command=lambda x=q: (
                                self._nl_ent.delete(0, tk.END),
                                self._nl_ent.insert(0, x),
                                self._run_nl_query()))
            btn.pack(side="left", padx=(0, 4))

        # Next Service input (hidden by default)
        self._ns_input_frame = tk.Frame(toggle, bg=C["card"])
        nsf = tk.Frame(self._ns_input_frame, bg=C["card"])
        nsf.pack(fill="x", padx=14, pady=(0, 8))
        tk.Label(nsf, text="VEHICLE NUMBER TO PREDICT NEXT SERVICE:",
                 bg=C["card"], fg=C["text3"], font=F["label"]).pack(anchor="w", pady=(0, 4))
        ns_row = tk.Frame(nsf, bg=C["card"])
        ns_row.pack(fill="x")
        self._ns_ent = Field(ns_row, width=20)
        self._ns_ent.pack(side="left", ipady=6)
        self._ns_ent.bind("<Return>", lambda e: self._run_next_service())
        tk.Label(nsf,
                 text="Analyzes past service intervals and predicts upcoming needs",
                 bg=C["card"], fg=C["text3"], font=F["micro"]).pack(anchor="w", pady=(3, 0))

        # Health Score input (hidden by default)
        self._health_input_frame = tk.Frame(toggle, bg=C["card"])
        hif = tk.Frame(self._health_input_frame, bg=C["card"])
        hif.pack(fill="x", padx=14, pady=(0, 8))
        tk.Label(hif, text="VEHICLE NUMBER FOR HEALTH SCORE:",
                 bg=C["card"], fg=C["text3"], font=F["label"]).pack(anchor="w", pady=(0, 4))
        hi_row = tk.Frame(hif, bg=C["card"])
        hi_row.pack(fill="x")
        self._health_ent = Field(hi_row, width=20)
        self._health_ent.pack(side="left", ipady=6)
        self._health_ent.bind("<Return>", lambda e: self._run_health_score())
        tk.Label(hif,
                 text="Scores 0-100 based on age, maintenance frequency and total cost",
                 bg=C["card"], fg=C["text3"], font=F["micro"]).pack(anchor="w", pady=(3, 0))

        # Summary chips
        self._ana_summary = tk.Frame(top, bg=C["root"])
        self._ana_summary.pack(fill="x", pady=(0, 6))

        # Scrollable results
        bot = tk.Frame(t, bg=C["root"])
        bot.grid(row=1, column=0, sticky="nsew")
        bot.columnconfigure(0, weight=1)
        bot.rowconfigure(0, weight=1)

        canvas = tk.Canvas(bot, bg=C["root"], highlightthickness=0)
        sb = ttk.Scrollbar(bot, orient="vertical", command=canvas.yview)
        self._ana_inner = tk.Frame(canvas, bg=C["root"])
        self._ana_inner.bind("<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self._ana_inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    def _set_ana_mode(self, mode):
        self._ana_mode.set(mode)
        for btn in [self._btn_maint_ana, self._btn_fuel_ana,
                    self._btn_summary_ana, self._btn_diagnose,
                    self._btn_billcheck, self._btn_nlquery,
                    self._btn_costredu, self._btn_nextservice,
                    self._btn_health]:
            btn.config(bg=C["card"], fg=C["cyan"])
        active = {"maintenance":  self._btn_maint_ana,
                  "fuel":         self._btn_fuel_ana,
                  "summary":      self._btn_summary_ana,
                  "diagnose":     self._btn_diagnose,
                  "billcheck":    self._btn_billcheck,
                  "nlquery":      self._btn_nlquery,
                  "costredu":     self._btn_costredu,
                  "nextservice":  self._btn_nextservice,
                  "health":       self._btn_health}
        active[mode].config(bg=C["cyan"], fg="white")
        for f in [self._diag_input_frame, self._bill_input_frame,
                  self._nl_input_frame, self._ns_input_frame,
                  self._health_input_frame]:
            f.pack_forget()
        show = {"diagnose":    self._diag_input_frame,
                "billcheck":   self._bill_input_frame,
                "nlquery":     self._nl_input_frame,
                "nextservice": self._ns_input_frame,
                "health":      self._health_input_frame}
        if mode in show:
            show[mode].pack(fill="x", pady=(4, 0))

    def _run_current_analysis(self):
        m = self._ana_mode.get()
        if m == "fuel":           self._run_fuel_analysis()
        elif m == "summary":      self._run_manager_summary()
        elif m == "diagnose":     self._run_diagnosis()
        elif m == "billcheck":    self._run_bill_check()
        elif m == "nlquery":      self._run_nl_query()
        elif m == "costredu":     self._run_cost_reduction()
        elif m == "nextservice":  self._run_next_service()
        elif m == "health":       self._run_health_score()
        else:                     self._run_analysis()

    def _analyze_fleet(self):
        """
        Rules-based predictive analysis.
        Returns list of dicts: {v_no, risk, reasons, actions}
        """
        results = []
        buses = db_read("SELECT v_no, make, year_p FROM bus_history")

        for bus in buses:
            v_no  = bus[0]
            make  = bus[1] or ""
            year  = bus[2] or ""
            risks = []
            actions = []

            # ── Rule 1: Service frequency ──────────────
            svc_count = db_read(
                "SELECT COUNT(*) FROM maintenance WHERE v_no=?", (v_no,))[0][0]
            last_svc = db_read(
                "SELECT date FROM maintenance WHERE v_no=? ORDER BY date DESC LIMIT 1",
                (v_no,))
            last_date = last_svc[0][0] if last_svc else None

            days_since = None
            if last_date:
                for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
                    try:
                        d = datetime.strptime(last_date, fmt)
                        days_since = (datetime.today() - d).days
                        break
                    except ValueError:
                        pass

            if days_since is None:
                risks.append("No maintenance record found")
                actions.append("Schedule immediate inspection")
            elif days_since > 180:
                risks.append(f"Last service was {days_since} days ago (over 6 months)")
                actions.append("Schedule service immediately")
            elif days_since > 90:
                risks.append(f"Last service was {days_since} days ago (over 3 months)")
                actions.append("Plan service within 2 weeks")

            # ── Rule 2: Repeated same service type ─────
            repeat = db_read("""
                SELECT service_type, COUNT(*) as cnt
                FROM maintenance WHERE v_no=?
                GROUP BY service_type HAVING cnt >= 3
                ORDER BY cnt DESC LIMIT 3""", (v_no,))
            for r in repeat:
                risks.append(f"'{r[0]}' repeated {r[1]} times — possible recurring issue")
                actions.append(f"Inspect root cause of repeated {r[0]}")

            # ── Rule 3: High maintenance cost ──────────
            total_cost = db_read(
                "SELECT SUM(CAST(amount AS REAL)) FROM maintenance WHERE v_no=?",
                (v_no,))[0][0] or 0
            if total_cost > 100000:
                risks.append(f"Total maintenance cost Rs.{total_cost:,.0f} — very high")
                actions.append("Evaluate if replacement is more cost-effective")
            elif total_cost > 50000:
                risks.append(f"Total maintenance cost Rs.{total_cost:,.0f} — above average")
                actions.append("Review maintenance spending pattern")

            # ── Rule 4: Old vehicle ─────────────────────
            if year:
                try:
                    age = datetime.today().year - int(year)
                    if age >= 15:
                        risks.append(f"Vehicle is {age} years old — high wear risk")
                        actions.append("Consider full overhaul or replacement planning")
                    elif age >= 10:
                        risks.append(f"Vehicle is {age} years old — moderate wear")
                        actions.append("Increase inspection frequency")
                except ValueError:
                    pass

            # ── Rule 5: Low mileage efficiency ─────────
            mileage_rows = db_read(
                "SELECT AVG(CAST(mileage AS REAL)) FROM bus_running WHERE v_no=?",
                (v_no,))
            avg_mileage = mileage_rows[0][0] if mileage_rows[0][0] else None
            if avg_mileage and avg_mileage < 4.0:
                risks.append(f"Average mileage {avg_mileage:.1f} km/L — very low fuel efficiency")
                actions.append("Check engine tuning, air filter and tyre pressure")
            elif avg_mileage and avg_mileage < 6.0:
                risks.append(f"Average mileage {avg_mileage:.1f} km/L — below average")
                actions.append("Service engine and check fuel system")

            # ── Determine risk level ────────────────────
            if not risks:
                risk_level = "Low"
                risks   = ["No significant issues detected"]
                actions = ["Continue regular maintenance schedule"]
            elif len(risks) >= 3 or any("immediately" in a.lower() for a in actions):
                risk_level = "High"
            elif len(risks) >= 2:
                risk_level = "Medium"
            else:
                risk_level = "Low"

            results.append({
                "v_no":    v_no,
                "make":    make,
                "risk":    risk_level,
                "reasons": risks,
                "actions": actions,
                "cost":    total_cost,
                "services":svc_count,
            })

        # Sort: High first, then Medium, then Low
        order = {"High": 0, "Medium": 1, "Low": 2}
        results.sort(key=lambda x: order[x["risk"]])
        return results

    def _run_analysis(self):
        for w in self._ana_inner.winfo_children(): w.destroy()
        for w in self._ana_summary.winfo_children(): w.destroy()

        results = self._analyze_fleet()

        if not results:
            tk.Label(self._ana_inner,
                     text="No buses found. Register buses in Bus History first.",
                     bg=C["root"], fg=C["text3"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return

        # Summary chips
        high   = sum(1 for r in results if r["risk"] == "High")
        medium = sum(1 for r in results if r["risk"] == "Medium")
        low    = sum(1 for r in results if r["risk"] == "Low")

        sf = tk.Frame(self._ana_summary, bg=C["root"])
        sf.pack(fill="x", padx=4, pady=4)
        for count, label, color in [
            (high,   f"High Risk",   C["rose"]),
            (medium, f"Medium Risk", C["amber"]),
            (low,    f"Low Risk",    C["green"]),
            (len(results), "Total Buses", C["blue"]),
        ]:
            chip = tk.Frame(sf, bg=color)
            chip.pack(side="left", padx=(0, 10))
            tk.Label(chip, text=f"  {count}  ", bg=color, fg="white",
                     font=("Segoe UI", 15, "bold")).pack(side="left")
            tk.Label(chip, text=f" {label}  ", bg=color, fg="white",
                     font=F["small"]).pack(side="left")

        self._ana_info.config(
            text=f"Analysis complete — {len(results)} buses analyzed at "
                 f"{datetime.now().strftime('%d %b %Y  %H:%M:%S')}")

        # Risk colors
        risk_meta = {
            "High":   (C["rose"],  "#fff5f5"),
            "Medium": (C["amber"], "#fffbeb"),
            "Low":    (C["green"], "#f0fdf4"),
        }

        # Render cards
        for r in results:
            col, bg = risk_meta[r["risk"]]

            card_f = tk.Frame(self._ana_inner, bg=bg,
                              highlightthickness=1, highlightbackground=col)
            card_f.pack(fill="x", padx=8, pady=5)
            tk.Frame(card_f, bg=col, width=6).pack(side="left", fill="y")

            body = tk.Frame(card_f, bg=bg)
            body.pack(side="left", fill="both", expand=True, padx=14, pady=10)

            # Header row
            hrow = tk.Frame(body, bg=bg)
            hrow.pack(fill="x")
            tk.Label(hrow, text=f"🚌  {r['v_no']}",
                     bg=bg, fg=col,
                     font=("Segoe UI", 11, "bold")).pack(side="left")
            if r["make"]:
                tk.Label(hrow, text=f"  {r['make']}",
                         bg=bg, fg=C["text3"], font=F["small"]).pack(side="left")

            # Risk badge + stats
            badge_row = tk.Frame(body, bg=bg)
            badge_row.pack(fill="x", pady=(4, 6))
            tk.Label(badge_row, text=f"  {r['risk'].upper()} RISK  ",
                     bg=col, fg="white",
                     font=("Segoe UI", 8, "bold")).pack(side="left")
            tk.Label(badge_row,
                     text=f"   Services: {r['services']}   |   "
                          f"Total Cost: Rs.{r['cost']:,.0f}",
                     bg=bg, fg=C["text3"], font=F["micro"]).pack(side="left", padx=8)

            # Two columns: Reasons | Actions
            cols_f = tk.Frame(body, bg=bg)
            cols_f.pack(fill="x")
            cols_f.columnconfigure(0, weight=1)
            cols_f.columnconfigure(1, weight=1)

            # Reasons
            left = tk.Frame(cols_f, bg=bg)
            left.grid(row=0, column=0, sticky="nw", padx=(0, 10))
            tk.Label(left, text="⚠  Identified Issues",
                     bg=bg, fg=C["text2"],
                     font=("Segoe UI", 8, "bold")).pack(anchor="w")
            for reason in r["reasons"]:
                tk.Label(left, text=f"  • {reason}",
                         bg=bg, fg=C["text"],
                         font=F["micro"], wraplength=380,
                         justify="left").pack(anchor="w", pady=1)

            # Actions
            right = tk.Frame(cols_f, bg=bg)
            right.grid(row=0, column=1, sticky="nw")
            tk.Label(right, text="✅  Recommended Actions",
                     bg=bg, fg=C["text2"],
                     font=("Segoe UI", 8, "bold")).pack(anchor="w")
            for action in r["actions"]:
                tk.Label(right, text=f"  → {action}",
                         bg=bg, fg=C["text"],
                         font=F["micro"], wraplength=380,
                         justify="left").pack(anchor="w", pady=1)

    # ══════════════════════════════════════════════════
    #  FUEL EFFICIENCY ANALYSIS
    # ══════════════════════════════════════════════════

    def _analyze_fuel(self):
        results = []
        buses = db_read("SELECT DISTINCT v_no FROM bus_running")
        for row in buses:
            v_no = row[0]
            logs = db_read("""
                SELECT date, CAST(mileage AS REAL), CAST(diesel AS REAL),
                       CAST(total_km AS REAL)
                FROM bus_running
                WHERE v_no=? AND mileage IS NOT NULL AND mileage != ''
                ORDER BY date""", (v_no,))
            if not logs: continue
            mileages  = [r[1] for r in logs if r[1] and r[1] > 0]
            diesels   = [r[2] for r in logs if r[2] and r[2] > 0]
            total_kms = [r[3] for r in logs if r[3] and r[3] > 0]
            if not mileages: continue
            avg_mileage  = sum(mileages) / len(mileages)
            total_diesel = sum(diesels)
            total_km     = sum(total_kms)
            trip_count   = len(logs)
            issues = []; suggestions = []; severity = "Good"

            if avg_mileage < 4.0:
                issues.append(f"Very poor mileage: {avg_mileage:.1f} km/L (below 4.0)")
                suggestions.append("Check engine condition, air filter and injectors")
                suggestions.append("Inspect tyre pressure and wheel alignment")
                severity = "Poor"
            elif avg_mileage < 6.0:
                issues.append(f"Below average mileage: {avg_mileage:.1f} km/L (below 6.0)")
                suggestions.append("Service engine and clean fuel system")
                severity = "Average"

            if len(mileages) >= 3:
                drops = []
                for i in range(1, len(mileages)):
                    prev, curr = mileages[i-1], mileages[i]
                    if prev > 0:
                        drop_pct = ((prev - curr) / prev) * 100
                        if drop_pct >= 25:
                            drops.append({"date": logs[i][0],
                                          "from": round(prev,1),
                                          "to":   round(curr,1),
                                          "drop": round(drop_pct,1)})
                for d in drops[:3]:
                    issues.append(f"Sudden drop on {d['date']}: "
                                  f"{d['from']} → {d['to']} km/L ({d['drop']}% drop)")
                if drops:
                    suggestions.append("Inspect fuel system after sudden drop dates")
                    suggestions.append("Check for overloading or route changes")
                    if severity == "Good": severity = "Average"

            if total_km > 0:
                consumption = total_diesel / total_km * 100
                if consumption > 25:
                    issues.append(f"High fuel consumption: {consumption:.1f} L/100km")
                    suggestions.append("Check for fuel leaks and engine tuning")
                    if severity == "Good": severity = "Average"

            if len(mileages) >= 4:
                mean = avg_mileage
                std_dev = (sum((m-mean)**2 for m in mileages)/len(mileages))**0.5
                cv = (std_dev/mean*100) if mean > 0 else 0
                if cv > 30:
                    issues.append(f"Inconsistent mileage (variation: {cv:.0f}%) — driving pattern issue")
                    suggestions.append("Train driver on fuel-efficient driving")

            if not issues:
                issues      = ["Mileage is within acceptable range"]
                suggestions = ["Maintain current maintenance schedule"]

            results.append({"v_no": v_no, "avg_mileage": round(avg_mileage,2),
                             "trips": trip_count, "total_km": round(total_km,1),
                             "total_diesel": round(total_diesel,1),
                             "issues": issues, "suggestions": suggestions,
                             "severity": severity})

        results.sort(key=lambda x: {"Poor":0,"Average":1,"Good":2}.get(x["severity"],3))
        return results

    def _run_fuel_analysis(self):
        for w in self._ana_inner.winfo_children(): w.destroy()
        for w in self._ana_summary.winfo_children(): w.destroy()
        results = self._analyze_fuel()
        if not results:
            tk.Label(self._ana_inner,
                     text="No fuel logs found. Add trip logs in Running Logs first.",
                     bg=C["root"], fg=C["text3"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return
        poor    = sum(1 for r in results if r["severity"] == "Poor")
        average = sum(1 for r in results if r["severity"] == "Average")
        good    = sum(1 for r in results if r["severity"] == "Good")
        sf = tk.Frame(self._ana_summary, bg=C["root"])
        sf.pack(fill="x", padx=4, pady=4)
        for count, label, color in [
            (poor,    "Poor Efficiency",    C["rose"]),
            (average, "Average Efficiency", C["amber"]),
            (good,    "Good Efficiency",    C["green"]),
            (len(results), "Total Vehicles", C["blue"]),
        ]:
            chip = tk.Frame(sf, bg=color)
            chip.pack(side="left", padx=(0,10))
            tk.Label(chip, text=f"  {count}  ", bg=color, fg="white",
                     font=("Segoe UI",15,"bold")).pack(side="left")
            tk.Label(chip, text=f" {label}  ", bg=color, fg="white",
                     font=F["small"]).pack(side="left")
        self._ana_info.config(
            text=f"Fuel analysis — {len(results)} vehicles — "
                 f"{datetime.now().strftime('%d %b %Y  %H:%M:%S')}")
        sev_meta = {"Poor":(C["rose"],"#fff5f5"),
                    "Average":(C["amber"],"#fffbeb"),
                    "Good":(C["green"],"#f0fdf4")}
        for r in results:
            col, bg = sev_meta[r["severity"]]
            cf2 = tk.Frame(self._ana_inner, bg=bg,
                           highlightthickness=1, highlightbackground=col)
            cf2.pack(fill="x", padx=8, pady=5)
            tk.Frame(cf2, bg=col, width=6).pack(side="left", fill="y")
            body = tk.Frame(cf2, bg=bg)
            body.pack(side="left", fill="both", expand=True, padx=14, pady=10)
            hrow = tk.Frame(body, bg=bg)
            hrow.pack(fill="x")
            tk.Label(hrow, text=f"🚌  {r['v_no']}", bg=bg, fg=col,
                     font=("Segoe UI",11,"bold")).pack(side="left")
            tk.Label(hrow, text=f"  {r['severity'].upper()} EFFICIENCY  ",
                     bg=col, fg="white",
                     font=("Segoe UI",8,"bold")).pack(side="left", padx=8)
            stats = tk.Frame(body, bg=bg)
            stats.pack(fill="x", pady=(4,6))
            for lbl2, val in [("Avg Mileage", f"{r['avg_mileage']} km/L"),
                               ("Total Trips", str(r["trips"])),
                               ("Total KM",    f"{r['total_km']} km"),
                               ("Diesel Used", f"{r['total_diesel']} L")]:
                box = tk.Frame(stats, bg=C["card2"],
                               highlightthickness=1, highlightbackground=C["border"])
                box.pack(side="left", padx=(0,8))
                tk.Label(box, text=f"  {val}  ", bg=C["card2"], fg=col,
                         font=("Segoe UI",10,"bold")).pack()
                tk.Label(box, text=f"  {lbl2}  ", bg=C["card2"],
                         fg=C["text3"], font=F["micro"]).pack()
            cols_f = tk.Frame(body, bg=bg)
            cols_f.pack(fill="x")
            cols_f.columnconfigure(0, weight=1)
            cols_f.columnconfigure(1, weight=1)
            left = tk.Frame(cols_f, bg=bg)
            left.grid(row=0, column=0, sticky="nw", padx=(0,10))
            tk.Label(left, text="⚠  Issues Detected", bg=bg, fg=C["text2"],
                     font=("Segoe UI",8,"bold")).pack(anchor="w")
            for issue in r["issues"]:
                tk.Label(left, text=f"  • {issue}", bg=bg, fg=C["text"],
                         font=F["micro"], wraplength=380,
                         justify="left").pack(anchor="w", pady=1)
            right = tk.Frame(cols_f, bg=bg)
            right.grid(row=0, column=1, sticky="nw")
            tk.Label(right, text="✅  Suggestions", bg=bg, fg=C["text2"],
                     font=("Segoe UI",8,"bold")).pack(anchor="w")
            for sug in r["suggestions"]:
                tk.Label(right, text=f"  → {sug}", bg=bg, fg=C["text"],
                         font=F["micro"], wraplength=380,
                         justify="left").pack(anchor="w", pady=1)

    # ══════════════════════════════════════════════════
    #  MANAGER SUMMARY
    # ══════════════════════════════════════════════════

    def _generate_summary_data(self):
        """Collect all system data and generate actionable insights."""
        today = datetime.today()
        s = {}

        # ── Fleet overview ──────────────────────────
        s["total_buses"]    = db_read("SELECT COUNT(*) FROM bus_history")[0][0]
        s["total_services"] = db_read("SELECT COUNT(*) FROM maintenance")[0][0]
        s["total_trips"]    = db_read("SELECT COUNT(*) FROM bus_running")[0][0]

        # ── Cost analysis ───────────────────────────
        cost_row = db_read("SELECT SUM(CAST(amount AS REAL)) FROM maintenance")[0][0]
        s["total_cost"] = cost_row or 0.0

        # This month cost
        m = today.strftime("%m")
        y = today.strftime("%Y")
        month_cost = db_read("""
            SELECT SUM(CAST(amount AS REAL)) FROM maintenance
            WHERE substr(date,4,2)=? AND substr(date,7,4)=?""", (m, y))[0][0]
        s["month_cost"] = month_cost or 0.0

        # Highest cost vehicle
        top_cost = db_read("""
            SELECT v_no, SUM(CAST(amount AS REAL)) as total
            FROM maintenance GROUP BY v_no ORDER BY total DESC LIMIT 1""")
        s["top_cost_bus"]   = top_cost[0][0] if top_cost else "—"
        s["top_cost_amount"]= top_cost[0][1] if top_cost else 0

        # Most serviced vehicle
        most_svc = db_read("""
            SELECT v_no, COUNT(*) as cnt
            FROM maintenance GROUP BY v_no ORDER BY cnt DESC LIMIT 1""")
        s["most_serviced_bus"]   = most_svc[0][0] if most_svc else "—"
        s["most_serviced_count"] = most_svc[0][1] if most_svc else 0

        # ── Expiry alerts ───────────────────────────
        alerts = check_alerts()
        s["expired"]  = [a for a in alerts if a["level"] == "danger"]
        s["warning30"]= [a for a in alerts if a["level"] == "warning"]
        s["info60"]   = [a for a in alerts if a["level"] == "info"]

        # ── Fuel insights ───────────────────────────
        avg_mil = db_read("""
            SELECT AVG(CAST(mileage AS REAL)) FROM bus_running
            WHERE mileage IS NOT NULL AND mileage != ''""")[0][0]
        s["fleet_avg_mileage"] = round(avg_mil, 2) if avg_mil else 0

        total_diesel = db_read("""
            SELECT SUM(CAST(diesel AS REAL)) FROM bus_running""")[0][0]
        s["total_diesel"] = round(total_diesel, 1) if total_diesel else 0

        # Poor mileage buses
        poor_buses = db_read("""
            SELECT v_no, AVG(CAST(mileage AS REAL)) as avg
            FROM bus_running WHERE mileage IS NOT NULL AND mileage != ''
            GROUP BY v_no HAVING avg < 6.0 ORDER BY avg ASC LIMIT 3""")
        s["poor_mileage_buses"] = poor_buses or []

        # ── Maintenance trends ──────────────────────
        # Buses with no service in 90+ days
        overdue = []
        buses = db_read("SELECT v_no FROM bus_history")
        for b in buses:
            last = db_read("""
                SELECT date FROM maintenance WHERE v_no=?
                ORDER BY date DESC LIMIT 1""", (b[0],))
            if not last:
                overdue.append((b[0], "Never serviced"))
                continue
            last_date = last[0][0]
            for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
                try:
                    d = datetime.strptime(last_date, fmt)
                    days = (today - d).days
                    if days > 90:
                        overdue.append((b[0], f"{days} days ago"))
                    break
                except ValueError:
                    pass
        s["overdue_buses"] = overdue

        # Most common service type
        common_svc = db_read("""
            SELECT service_type, COUNT(*) as cnt
            FROM maintenance GROUP BY service_type ORDER BY cnt DESC LIMIT 3""")
        s["common_services"] = common_svc or []

        # ── Positive trends ─────────────────────────
        # Buses with good mileage
        good_buses = db_read("""
            SELECT v_no, AVG(CAST(mileage AS REAL)) as avg
            FROM bus_running WHERE mileage IS NOT NULL AND mileage != ''
            GROUP BY v_no HAVING avg >= 8.0 ORDER BY avg DESC LIMIT 3""")
        s["good_mileage_buses"] = good_buses or []

        # Recent services this month
        s["services_this_month"] = db_read("""
            SELECT COUNT(*) FROM maintenance
            WHERE substr(date,4,2)=? AND substr(date,7,4)=?""", (m, y))[0][0] or 0

        return s

    def _run_manager_summary(self):
        for w in self._ana_inner.winfo_children(): w.destroy()
        for w in self._ana_summary.winfo_children(): w.destroy()

        s = self._generate_summary_data()

        self._ana_info.config(
            text=f"Summary generated — {datetime.now().strftime('%d %b %Y  %H:%M:%S')}")

        # ── Header banner ────────────────────────────
        banner = tk.Frame(self._ana_inner, bg=C["purple"])
        banner.pack(fill="x", padx=8, pady=(8, 6))
        tk.Label(banner,
                 text=f"  MANAGER SUMMARY REPORT  —  {datetime.now().strftime('%d %B %Y')}",
                 bg=C["purple"], fg="white",
                 font=("Segoe UI", 11, "bold")).pack(side="left", padx=16, pady=10)
        tk.Label(banner,
                 text=f"Generated by: {self.username}  ",
                 bg=C["purple"], fg="#e0d4ff",
                 font=F["micro"]).pack(side="right", padx=16)

        def section(title, color, icon):
            f = tk.Frame(self._ana_inner, bg=C["card"],
                         highlightthickness=1, highlightbackground=color)
            f.pack(fill="x", padx=8, pady=4)
            hdr = tk.Frame(f, bg=color)
            hdr.pack(fill="x")
            tk.Label(hdr, text=f"  {icon}  {title}",
                     bg=color, fg="white",
                     font=("Segoe UI", 9, "bold")).pack(side="left", padx=8, pady=6)
            body = tk.Frame(f, bg=C["card"])
            body.pack(fill="x", padx=16, pady=10)
            return body

        def row(parent, label, value, val_color=None):
            r = tk.Frame(parent, bg=C["card"])
            r.pack(fill="x", pady=2)
            tk.Label(r, text=f"  {label}", bg=C["card"],
                     fg=C["text3"], font=F["small"], width=32,
                     anchor="w").pack(side="left")
            tk.Label(r, text=value, bg=C["card"],
                     fg=val_color or C["text"],
                     font=("Segoe UI", 9, "bold")).pack(side="left")

        def bullet(parent, text, color=None):
            r = tk.Frame(parent, bg=C["card"])
            r.pack(fill="x", pady=1)
            tk.Label(r, text="  •", bg=C["card"],
                     fg=color or C["text3"], font=F["small"]).pack(side="left")
            tk.Label(r, text=f"  {text}", bg=C["card"],
                     fg=C["text"], font=F["small"],
                     wraplength=700, justify="left").pack(side="left")

        # ── 1. Fleet Overview ────────────────────────
        b1 = section("FLEET OVERVIEW", C["blue"], "🚌")
        row(b1, "Total Buses Registered",  str(s["total_buses"]),  C["blue"])
        row(b1, "Total Maintenance Jobs",  str(s["total_services"]), C["blue"])
        row(b1, "Total Trip Logs",         str(s["total_trips"]),  C["blue"])
        row(b1, "Services This Month",     str(s["services_this_month"]), C["green"])

        # ── 2. Cost Highlights ───────────────────────
        b2 = section("COST HIGHLIGHTS", C["purple"], "💰")
        row(b2, "Total Maintenance Cost",
            f"Rs. {s['total_cost']:,.2f}", C["purple"])
        row(b2, "This Month's Cost",
            f"Rs. {s['month_cost']:,.2f}",
            C["rose"] if s["month_cost"] > 20000 else C["green"])
        row(b2, "Highest Cost Vehicle",
            f"{s['top_cost_bus']}  —  Rs. {s['top_cost_amount']:,.0f}",
            C["rose"])
        row(b2, "Most Serviced Vehicle",
            f"{s['most_serviced_bus']}  ({s['most_serviced_count']} services)",
            C["amber"])
        if s["common_services"]:
            row(b2, "Top Service Types", "", C["text3"])
            for svc in s["common_services"]:
                bullet(b2, f"{svc[0]}  —  {svc[1]} times", C["purple"])

        # ── 3. Problems to Address ───────────────────
        b3 = section("PROBLEMS TO ADDRESS", C["rose"], "⚠")
        has_problem = False

        if s["expired"]:
            has_problem = True
            row(b3, f"{len(s['expired'])} document(s) EXPIRED:", "", C["rose"])
            for a in s["expired"][:5]:
                bullet(b3, f"Bus {a['bus']} — {a['msg']}", C["rose"])

        if s["warning30"]:
            has_problem = True
            row(b3, f"{len(s['warning30'])} expiring within 30 days:", "", C["amber"])
            for a in s["warning30"][:5]:
                bullet(b3, f"Bus {a['bus']} — {a['msg']}", C["amber"])

        if s["overdue_buses"]:
            has_problem = True
            row(b3, f"{len(s['overdue_buses'])} bus(es) overdue for service:", "", C["rose"])
            for vno, when in s["overdue_buses"][:5]:
                bullet(b3, f"Bus {vno} — last service: {when}", C["rose"])

        if s["poor_mileage_buses"]:
            has_problem = True
            row(b3, "Poor fuel efficiency buses:", "", C["amber"])
            for vno, avg in s["poor_mileage_buses"]:
                bullet(b3, f"Bus {vno} — avg {avg:.1f} km/L (below 6.0)", C["amber"])

        if not has_problem:
            bullet(b3, "No critical problems detected. Fleet is in good condition.",
                   C["green"])

        # ── 4. Positive Trends ───────────────────────
        b4 = section("POSITIVE TRENDS", C["green"], "✅")
        has_positive = False

        if s["good_mileage_buses"]:
            has_positive = True
            row(b4, "High efficiency buses:", "", C["green"])
            for vno, avg in s["good_mileage_buses"]:
                bullet(b4, f"Bus {vno} — avg {avg:.1f} km/L (excellent)", C["green"])

        if s["fleet_avg_mileage"] >= 7.0:
            has_positive = True
            bullet(b4, f"Fleet average mileage is good: {s['fleet_avg_mileage']} km/L",
                   C["green"])

        if s["services_this_month"] > 0:
            has_positive = True
            bullet(b4,
                   f"{s['services_this_month']} maintenance job(s) completed this month — "
                   "active fleet management", C["green"])

        if not s["expired"] and not s["warning30"]:
            has_positive = True
            bullet(b4, "All documents (Permit, Insurance, FC) are valid and up to date.",
                   C["green"])

        if not has_positive:
            bullet(b4, "Keep up regular maintenance to build positive trends.", C["text3"])

        # ── 5. Key Actions ───────────────────────────
        b5 = section("KEY ACTIONS FOR THIS WEEK", C["amber"], "📌")
        actions = []
        if s["expired"]:
            actions.append(f"URGENT: Renew expired documents for "
                           f"{', '.join(set(a['bus'] for a in s['expired'][:3]))}")
        if s["warning30"]:
            actions.append(f"Schedule renewal for documents expiring within 30 days")
        if s["overdue_buses"]:
            actions.append(f"Book service for overdue buses: "
                           f"{', '.join(v for v,_ in s['overdue_buses'][:3])}")
        if s["poor_mileage_buses"]:
            actions.append(f"Inspect fuel system for low-efficiency buses")
        if s["month_cost"] > 50000:
            actions.append(f"Review this month's maintenance spending — Rs.{s['month_cost']:,.0f}")
        if not actions:
            actions.append("No urgent actions required. Continue regular schedule.")

        for i, action in enumerate(actions, 1):
            r2 = tk.Frame(b5, bg=C["card"])
            r2.pack(fill="x", pady=2)
            tk.Label(r2, text=f"  {i}.", bg=C["card"], fg=C["amber"],
                     font=("Segoe UI", 9, "bold")).pack(side="left")
            tk.Label(r2, text=f"  {action}", bg=C["card"], fg=C["text"],
                     font=F["small"], wraplength=700,
                     justify="left").pack(side="left")

        # ── PDF Download button ──────────────────────
        pdf_bar = tk.Frame(self._ana_inner, bg=C["root"])
        pdf_bar.pack(fill="x", padx=8, pady=(10, 8))
        Btn(pdf_bar, "⬇  Download Monthly PDF Report",
            lambda: self._generate_monthly_pdf(s),
            bg=C["purple"]).pack(side="left")
        tk.Label(pdf_bar,
                 text=f"  Generates a professional PDF for "
                      f"{datetime.now().strftime('%B %Y')}",
                 bg=C["root"], fg=C["text3"], font=F["micro"]).pack(side="left", padx=10)

    # ══════════════════════════════════════════════════
    #  BUS PROBLEM DIAGNOSIS
    # ══════════════════════════════════════════════════
    def _run_diagnosis(self):
        problem = self._diag_ent.get().strip().lower()
        for w in self._ana_inner.winfo_children(): w.destroy()
        for w in self._ana_summary.winfo_children(): w.destroy()

        if not problem:
            tk.Label(self._ana_inner,
                     text="Please describe the bus problem above.",
                     bg=C["root"], fg=C["text3"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return

        result = self._diagnose(problem)
        self._ana_info.config(
            text=f"Diagnosis for: \"{self._diag_ent.get().strip()}\"")

        # Urgency banner
        urg_colors = {
            "CRITICAL": (C["rose"],  "#fff5f5"),
            "HIGH":     (C["amber"], "#fffbeb"),
            "MEDIUM":   (C["blue"],  "#eff6ff"),
            "LOW":      (C["green"], "#f0fdf4"),
        }
        urg_col, urg_bg = urg_colors.get(result["urgency"], (C["text2"], C["card2"]))

        banner = tk.Frame(self._ana_inner, bg=urg_col)
        banner.pack(fill="x", padx=8, pady=(8, 6))
        tk.Label(banner,
                 text=f"  🩺  URGENCY: {result['urgency']}  —  {result['urgency_note']}",
                 bg=urg_col, fg="white",
                 font=("Segoe UI", 11, "bold")).pack(side="left", padx=16, pady=10)

        def sec(title, color, icon):
            f = tk.Frame(self._ana_inner, bg=C["card"],
                         highlightthickness=1, highlightbackground=color)
            f.pack(fill="x", padx=8, pady=4)
            hdr = tk.Frame(f, bg=color)
            hdr.pack(fill="x")
            tk.Label(hdr, text=f"  {icon}  {title}",
                     bg=color, fg="white",
                     font=("Segoe UI", 9, "bold")).pack(side="left", padx=8, pady=7)
            body = tk.Frame(f, bg=C["card"])
            body.pack(fill="x", padx=16, pady=10)
            return body

        def item(parent, text, color=None):
            r = tk.Frame(parent, bg=C["card"])
            r.pack(fill="x", pady=2)
            tk.Label(r, text="  •", bg=C["card"],
                     fg=color or C["text3"], font=F["body"]).pack(side="left")
            tk.Label(r, text=f"  {text}", bg=C["card"],
                     fg=C["text"], font=F["body"],
                     wraplength=750, justify="left").pack(side="left")

        # Possible causes
        b1 = sec("POSSIBLE CAUSES", C["rose"], "⚠")
        for cause in result["causes"]:
            item(b1, cause, C["rose"])

        # Recommended checks
        b2 = sec("RECOMMENDED CHECKS", C["blue"], "🔍")
        for check in result["checks"]:
            item(b2, check, C["blue"])

        # Immediate actions
        b3 = sec("IMMEDIATE ACTIONS", C["amber"], "⚡")
        for action in result["actions"]:
            item(b3, action, C["amber"])

        # Tip
        if result.get("tip"):
            tip_f = tk.Frame(self._ana_inner, bg="#f0fdf4",
                             highlightthickness=1,
                             highlightbackground=C["green"])
            tip_f.pack(fill="x", padx=8, pady=4)
            tk.Label(tip_f,
                     text=f"  💡  TIP:  {result['tip']}",
                     bg="#f0fdf4", fg=C["green"],
                     font=F["body"], wraplength=800,
                     justify="left").pack(anchor="w", padx=12, pady=8)

    def _diagnose(self, problem):
        """
        Rules-based diagnosis engine.
        Matches keywords in problem description.
        """
        p = problem.lower()

        # ── Knowledge base ──────────────────────────
        KB = [
            {
                "keywords": ["overheat", "hot", "temperature", "boiling", "steam", "radiator"],
                "urgency": "CRITICAL",
                "urgency_note": "Stop the bus immediately",
                "causes": [
                    "Coolant level low or leaking",
                    "Radiator blocked or damaged",
                    "Water pump failure",
                    "Thermostat stuck closed",
                    "Head gasket blown",
                    "Fan belt broken or loose",
                ],
                "checks": [
                    "Check coolant level in reservoir (engine cold)",
                    "Inspect radiator for leaks or blockage",
                    "Check fan belt condition and tension",
                    "Verify water pump is circulating coolant",
                    "Look for white smoke from exhaust (head gasket sign)",
                ],
                "actions": [
                    "Stop engine immediately — do not drive overheated bus",
                    "Allow engine to cool completely before opening radiator cap",
                    "Top up coolant if low",
                    "Call mechanic if overheating persists",
                ],
                "tip": "Never open the radiator cap when engine is hot — risk of severe burns."
            },
            {
                "keywords": ["black smoke", "dark smoke", "smoke exhaust", "exhaust smoke"],
                "urgency": "HIGH",
                "urgency_note": "Service within 2 days",
                "causes": [
                    "Rich fuel mixture — too much fuel burning",
                    "Clogged air filter restricting airflow",
                    "Faulty fuel injectors",
                    "Turbocharger failure (if fitted)",
                    "Worn piston rings or cylinder liners",
                ],
                "checks": [
                    "Inspect and replace air filter if clogged",
                    "Check fuel injectors for proper spray pattern",
                    "Test turbocharger boost pressure",
                    "Check engine oil for fuel contamination",
                ],
                "actions": [
                    "Replace air filter immediately",
                    "Have injectors tested and cleaned",
                    "Reduce load on bus until repaired",
                ],
                "tip": "Black smoke usually means incomplete combustion — air filter is the first thing to check."
            },
            {
                "keywords": ["white smoke", "white exhaust", "steam exhaust"],
                "urgency": "CRITICAL",
                "urgency_note": "Do not operate — possible engine damage",
                "causes": [
                    "Coolant entering combustion chamber (head gasket failure)",
                    "Cracked cylinder head or engine block",
                    "Water in fuel tank",
                ],
                "checks": [
                    "Check coolant level — if dropping without visible leak, head gasket suspect",
                    "Check engine oil for milky appearance (coolant mixing)",
                    "Inspect fuel for water contamination",
                ],
                "actions": [
                    "Stop operating the bus immediately",
                    "Do not add coolant and run — engine damage will worsen",
                    "Send to workshop for compression test",
                ],
                "tip": "Milky engine oil = coolant mixing with oil = head gasket failure. Immediate workshop visit required."
            },
            {
                "keywords": ["brake", "brakes", "brake fail", "brake noise", "squeaking brake",
                             "brake hard", "brake soft", "brake pedal"],
                "urgency": "CRITICAL",
                "urgency_note": "Do not operate until brakes are checked",
                "causes": [
                    "Brake pads worn out",
                    "Brake fluid low or leaking",
                    "Air in brake lines (soft pedal)",
                    "Brake drum or disc worn",
                    "Brake caliper seized",
                    "Air brake system pressure low (air brakes)",
                ],
                "checks": [
                    "Check brake pad thickness — replace if below 3mm",
                    "Inspect brake fluid level and condition",
                    "Check for brake fluid leaks at all wheels",
                    "Test brake pedal feel — spongy = air in lines",
                    "Check air pressure gauge (for air brake buses)",
                ],
                "actions": [
                    "Do not operate bus with brake issues",
                    "Replace worn brake pads immediately",
                    "Bleed brake lines if pedal is spongy",
                    "Top up brake fluid if low",
                ],
                "tip": "Squealing brakes = worn pads. Grinding brakes = metal on metal — immediate replacement needed."
            },
            {
                "keywords": ["battery", "dead battery", "not start", "won't start",
                             "no start", "starting problem", "starter"],
                "urgency": "HIGH",
                "urgency_note": "Service before next trip",
                "causes": [
                    "Battery discharged or dead",
                    "Battery terminals corroded or loose",
                    "Alternator not charging battery",
                    "Starter motor faulty",
                    "Fuel system issue (no fuel, clogged filter)",
                ],
                "checks": [
                    "Check battery voltage — should be 12.4V+ when off, 13.8V+ when running",
                    "Inspect battery terminals for corrosion — clean if needed",
                    "Test alternator output",
                    "Check starter motor for clicking sound",
                    "Verify fuel level and fuel filter condition",
                ],
                "actions": [
                    "Jump start if battery is flat",
                    "Clean corroded terminals with baking soda solution",
                    "Replace battery if over 3 years old and weak",
                    "Test alternator if battery keeps draining",
                ],
                "tip": "If battery dies frequently, the alternator may not be charging it — test both."
            },
            {
                "keywords": ["tyre", "tire", "flat tyre", "puncture", "tyre pressure",
                             "tyre wear", "uneven wear", "vibration"],
                "urgency": "HIGH",
                "urgency_note": "Check before operating",
                "causes": [
                    "Tyre puncture or slow leak",
                    "Incorrect tyre pressure",
                    "Wheel alignment out of specification",
                    "Worn or uneven tyre tread",
                    "Wheel balancing issue",
                ],
                "checks": [
                    "Check all tyre pressures (recommended: 90-110 PSI for bus tyres)",
                    "Inspect tyres for cuts, bulges or embedded objects",
                    "Check tread depth — replace if below 3mm",
                    "Look for uneven wear patterns (alignment issue)",
                    "Check wheel nuts for tightness",
                ],
                "actions": [
                    "Inflate to correct pressure immediately",
                    "Replace punctured or damaged tyre",
                    "Get wheel alignment checked if uneven wear",
                    "Balance wheels if vibration felt at speed",
                ],
                "tip": "Under-inflated tyres increase fuel consumption by up to 10% and wear faster."
            },
            {
                "keywords": ["oil", "engine oil", "oil leak", "oil pressure",
                             "low oil", "oil light", "burning oil"],
                "urgency": "HIGH",
                "urgency_note": "Check oil level before starting",
                "causes": [
                    "Engine oil level low",
                    "Oil leak from gaskets or seals",
                    "Oil pressure sensor faulty",
                    "Oil pump failure",
                    "Wrong grade of oil used",
                ],
                "checks": [
                    "Check oil level with dipstick — should be between MIN and MAX",
                    "Inspect under engine for oil puddles or drips",
                    "Check oil colour — black/thick = overdue change",
                    "Look for blue smoke from exhaust (burning oil)",
                    "Check oil pressure warning light",
                ],
                "actions": [
                    "Top up oil immediately if low",
                    "Do not run engine with oil pressure warning light on",
                    "Change oil if overdue or contaminated",
                    "Fix oil leaks before they worsen",
                ],
                "tip": "Check engine oil every week. Running low on oil can destroy the engine in minutes."
            },
            {
                "keywords": ["clutch", "gear", "gearbox", "transmission",
                             "hard gear", "gear slip", "clutch slip"],
                "urgency": "MEDIUM",
                "urgency_note": "Service within 1 week",
                "causes": [
                    "Clutch plate worn out",
                    "Clutch cable stretched or broken",
                    "Gearbox oil low",
                    "Synchronizer rings worn",
                    "Clutch pressure plate damaged",
                ],
                "checks": [
                    "Check clutch pedal free play — should be 20-30mm",
                    "Test clutch engagement point",
                    "Check gearbox oil level",
                    "Listen for grinding when changing gears",
                ],
                "actions": [
                    "Adjust clutch cable if pedal play is excessive",
                    "Top up gearbox oil if low",
                    "Replace clutch assembly if slipping",
                    "Avoid riding the clutch pedal",
                ],
                "tip": "Clutch slip = engine revs rise but speed doesn't increase. Replace clutch plate immediately."
            },
            {
                "keywords": ["ac", "air condition", "cooling", "no cool", "ac not working",
                             "hot inside", "cabin hot"],
                "urgency": "LOW",
                "urgency_note": "Service when convenient",
                "causes": [
                    "AC refrigerant (gas) low or empty",
                    "AC compressor not engaging",
                    "Condenser blocked or dirty",
                    "AC belt broken",
                    "Blower motor faulty",
                ],
                "checks": [
                    "Check if AC compressor clutch engages when AC is on",
                    "Inspect AC belt condition",
                    "Clean condenser fins if blocked with dust",
                    "Check refrigerant pressure with gauge",
                ],
                "actions": [
                    "Recharge AC gas if pressure is low",
                    "Replace AC belt if broken",
                    "Clean condenser",
                    "Test blower motor speeds",
                ],
                "tip": "AC gas should be recharged every 2 years for optimal cooling performance."
            },
            {
                "keywords": ["noise", "sound", "knocking", "rattling", "vibration",
                             "grinding", "squealing", "clunking"],
                "urgency": "MEDIUM",
                "urgency_note": "Diagnose within 3 days",
                "causes": [
                    "Loose body panels or exhaust",
                    "Worn suspension components (bushings, shock absorbers)",
                    "Engine knocking — low oil or fuel quality issue",
                    "Brake components loose or worn",
                    "Wheel bearing worn",
                    "Exhaust pipe loose or cracked",
                ],
                "checks": [
                    "Identify when noise occurs — acceleration, braking, turning or constant",
                    "Check all wheel bearings for play",
                    "Inspect suspension bushings and shock absorbers",
                    "Check exhaust system for loose joints",
                    "Verify engine oil level",
                ],
                "actions": [
                    "Tighten all loose bolts and brackets",
                    "Replace worn suspension parts",
                    "Investigate engine knock immediately if loud",
                ],
                "tip": "Note exactly when the noise happens — it helps the mechanic diagnose faster."
            },
            {
                "keywords": ["fuel", "mileage", "consumption", "poor mileage",
                             "fuel leak", "fuel smell", "petrol smell", "diesel smell"],
                "urgency": "HIGH",
                "urgency_note": "Check for leaks immediately",
                "causes": [
                    "Fuel leak from tank, pipes or injectors",
                    "Clogged fuel filter reducing efficiency",
                    "Faulty fuel injectors",
                    "Air filter clogged",
                    "Tyre pressure low",
                    "Overloading",
                ],
                "checks": [
                    "Inspect fuel lines and tank for leaks",
                    "Replace fuel filter if overdue",
                    "Check air filter condition",
                    "Verify tyre pressures",
                    "Check injector spray pattern",
                ],
                "actions": [
                    "Fix any fuel leaks immediately — fire hazard",
                    "Replace fuel and air filters",
                    "Reduce vehicle load",
                ],
                "tip": "Fuel smell = possible leak = fire risk. Stop and inspect immediately."
            },
        ]

        # Match keywords
        best_match = None
        best_score = 0
        for entry in KB:
            score = sum(1 for kw in entry["keywords"] if kw in p)
            if score > best_score:
                best_score = score
                best_match = entry

        # Default if no match
        if not best_match or best_score == 0:
            best_match = {
                "urgency": "MEDIUM",
                "urgency_note": "Have a mechanic inspect the bus",
                "causes": [
                    "Problem description not matched to known issue",
                    "Could be electrical, mechanical or body related",
                ],
                "checks": [
                    "Perform a full visual inspection of the bus",
                    "Check all fluid levels (oil, coolant, brake fluid)",
                    "Listen for unusual sounds during engine start",
                    "Check warning lights on dashboard",
                ],
                "actions": [
                    "Take bus to a qualified mechanic for diagnosis",
                    "Do not ignore recurring problems",
                    "Log the issue in Maintenance tab for tracking",
                ],
                "tip": "Try describing the problem with more detail — e.g. 'engine overheating' or 'brake noise'."
            }

        return best_match

    # ══════════════════════════════════════════════════
    #  NATURAL LANGUAGE QUERY ENGINE
    # ══════════════════════════════════════════════════
    def _nl_to_sql(self, query):
        """
        Convert natural language query to SQL.
        Pattern-matching based — no external API needed.
        Returns (sql, params, description) or (None, None, error_msg)
        """
        q = query.lower().strip()

        # ── Schema reference ────────────────────────
        # bus_history:  slno, v_no, make, seating, steering, year_p,
        #               chasis, engine, permit_valid, insurance_valid,
        #               bus_value, ins_cover, fc_valid
        # maintenance:  id, v_no, make, seating, steering, year_p,
        #               chasis, service_type, date, brand, vendor,
        #               size_cap, amount
        # bus_running:  id, fuel_type, date, v_no, brand, start_km,
        #               end_km, total_km, mileage, total_mileage, diesel
        # users:        id, username, role, hashed

        rules = [
            # ── Bus History queries ──────────────────
            (["show all buses", "list all buses", "all vehicles",
              "all buses", "bus list"],
             "SELECT slno, v_no, make, seating, year_p, permit_valid, "
             "insurance_valid, fc_valid FROM bus_history ORDER BY slno",
             [], "All registered buses"),

            (["total buses", "how many buses", "count buses",
              "number of buses", "bus count"],
             "SELECT COUNT(*) as total_buses FROM bus_history",
             [], "Total bus count"),

            (["bus value", "bus cost", "expensive bus", "costly bus",
              "highest value bus"],
             "SELECT v_no, make, bus_value FROM bus_history "
             "WHERE bus_value IS NOT NULL AND bus_value != '' "
             "ORDER BY CAST(bus_value AS REAL) DESC",
             [], "Buses by value"),

            (["old bus", "oldest bus", "oldest vehicle"],
             "SELECT v_no, make, year_p FROM bus_history "
             "ORDER BY CAST(year_p AS INTEGER) ASC LIMIT 10",
             [], "Oldest buses"),

            (["new bus", "newest bus", "latest bus"],
             "SELECT v_no, make, year_p FROM bus_history "
             "ORDER BY CAST(year_p AS INTEGER) DESC LIMIT 10",
             [], "Newest buses"),

            # ── Maintenance queries ──────────────────
            (["total maintenance cost", "total service cost",
              "total amount spent", "total spending", "how much spent"],
             "SELECT SUM(CAST(amount AS REAL)) as total_cost, "
             "COUNT(*) as total_services FROM maintenance",
             [], "Total maintenance cost"),

            (["most expensive service", "highest amount", "costliest service",
              "highest cost service", "maximum amount"],
             "SELECT v_no, service_type, date, amount FROM maintenance "
             "ORDER BY CAST(amount AS REAL) DESC LIMIT 10",
             [], "Most expensive services"),

            (["most services", "most maintenance", "most repaired",
              "which bus has most", "frequent maintenance"],
             "SELECT v_no, COUNT(*) as service_count, "
             "SUM(CAST(amount AS REAL)) as total_cost "
             "FROM maintenance GROUP BY v_no "
             "ORDER BY service_count DESC LIMIT 10",
             [], "Buses with most services"),

            (["tyre", "tire"],
             "SELECT v_no, date, brand, vendor, amount FROM maintenance "
             "WHERE LOWER(service_type) LIKE '%tyre%' ORDER BY date DESC",
             [], "Tyre services"),

            (["battery"],
             "SELECT v_no, date, brand, vendor, amount FROM maintenance "
             "WHERE LOWER(service_type) LIKE '%battery%' ORDER BY date DESC",
             [], "Battery services"),

            (["painting", "paint", "fc purpose"],
             "SELECT v_no, date, vendor, amount FROM maintenance "
             "WHERE LOWER(service_type) LIKE '%paint%' ORDER BY date DESC",
             [], "Painting services"),

            (["recent service", "latest service", "last service",
              "recent maintenance"],
             "SELECT v_no, service_type, date, amount FROM maintenance "
             "ORDER BY date DESC LIMIT 20",
             [], "Recent services"),

            (["service this month", "this month service",
              "maintenance this month"],
             f"SELECT v_no, service_type, date, amount FROM maintenance "
             f"WHERE substr(date,4,2)='{datetime.now().strftime('%m')}' "
             f"AND substr(date,7,4)='{datetime.now().strftime('%Y')}' "
             f"ORDER BY date DESC",
             [], "Services this month"),

            (["average cost", "avg cost", "average amount",
              "average maintenance"],
             "SELECT service_type, "
             "ROUND(AVG(CAST(amount AS REAL)),0) as avg_cost, "
             "COUNT(*) as count "
             "FROM maintenance GROUP BY service_type "
             "ORDER BY avg_cost DESC",
             [], "Average cost by service type"),

            (["vendor", "which vendor", "top vendor"],
             "SELECT vendor, COUNT(*) as jobs, "
             "SUM(CAST(amount AS REAL)) as total "
             "FROM maintenance WHERE vendor IS NOT NULL AND vendor != '' "
             "GROUP BY vendor ORDER BY jobs DESC LIMIT 10",
             [], "Top vendors"),

            # ── Running / Fuel queries ───────────────
            (["total trips", "how many trips", "trip count",
              "number of trips"],
             "SELECT COUNT(*) as total_trips, "
             "SUM(CAST(total_km AS REAL)) as total_km, "
             "SUM(CAST(diesel AS REAL)) as total_diesel "
             "FROM bus_running",
             [], "Trip summary"),

            (["trips this month", "this month trips",
              "fuel this month"],
             f"SELECT v_no, date, total_km, diesel, mileage "
             f"FROM bus_running "
             f"WHERE substr(date,4,2)='{datetime.now().strftime('%m')}' "
             f"AND substr(date,7,4)='{datetime.now().strftime('%Y')}' "
             f"ORDER BY date DESC",
             [], "Trips this month"),

            (["best mileage", "highest mileage", "fuel efficient",
              "good mileage"],
             "SELECT v_no, ROUND(AVG(CAST(mileage AS REAL)),2) as avg_mileage, "
             "COUNT(*) as trips "
             "FROM bus_running WHERE mileage IS NOT NULL AND mileage != '' "
             "GROUP BY v_no ORDER BY avg_mileage DESC LIMIT 10",
             [], "Best mileage buses"),

            (["worst mileage", "lowest mileage", "poor mileage",
              "bad mileage", "low mileage"],
             "SELECT v_no, ROUND(AVG(CAST(mileage AS REAL)),2) as avg_mileage, "
             "COUNT(*) as trips "
             "FROM bus_running WHERE mileage IS NOT NULL AND mileage != '' "
             "GROUP BY v_no ORDER BY avg_mileage ASC LIMIT 10",
             [], "Worst mileage buses"),

            (["total diesel", "diesel used", "fuel used",
              "total fuel"],
             "SELECT v_no, SUM(CAST(diesel AS REAL)) as total_diesel, "
             "SUM(CAST(total_km AS REAL)) as total_km "
             "FROM bus_running GROUP BY v_no "
             "ORDER BY total_diesel DESC",
             [], "Diesel usage by bus"),

            (["total km", "total distance", "km travelled",
              "distance covered"],
             "SELECT v_no, SUM(CAST(total_km AS REAL)) as total_km, "
             "COUNT(*) as trips "
             "FROM bus_running GROUP BY v_no "
             "ORDER BY total_km DESC",
             [], "Total KM by bus"),

            # ── Users ────────────────────────────────
            (["users", "all users", "list users", "who has access"],
             "SELECT id, username, role FROM users ORDER BY id",
             [], "System users"),
        ]

        # Match query to rules
        for keywords, sql, params, desc in rules:
            if any(kw in q for kw in keywords):
                return sql, params, desc

        # ── Specific vehicle query ───────────────────
        import re
        vno_match = re.search(r'\b([a-z0-9]{1,10})\b', q)

        if any(w in q for w in ["bus", "vehicle", "v_no"]) and vno_match:
            vno = vno_match.group(1).upper()
            if any(w in q for w in ["service", "maintenance", "repair"]):
                return (
                    "SELECT service_type, date, amount, vendor "
                    "FROM maintenance WHERE UPPER(v_no)=? ORDER BY date DESC",
                    [vno],
                    f"Services for bus {vno}")
            elif any(w in q for w in ["trip", "fuel", "km", "mileage"]):
                return (
                    "SELECT date, total_km, diesel, mileage "
                    "FROM bus_running WHERE UPPER(v_no)=? ORDER BY date DESC",
                    [vno],
                    f"Trips for bus {vno}")

        return None, None, None

    def _run_nl_query(self):
        for w in self._ana_inner.winfo_children(): w.destroy()
        for w in self._ana_summary.winfo_children(): w.destroy()

        query = self._nl_ent.get().strip()
        if not query:
            tk.Label(self._ana_inner,
                     text="Type a question above and press Enter or Run.",
                     bg=C["root"], fg=C["text3"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return

        sql, params, desc = self._nl_to_sql(query)

        if not sql:
            # Show helpful suggestions
            tk.Label(self._ana_inner,
                     text=f"Could not understand: \"{query}\"",
                     bg=C["root"], fg=C["rose"],
                     font=("Segoe UI", 11, "bold")).pack(pady=(30, 8))
            tk.Label(self._ana_inner,
                     text="Try one of the example queries below the input box.",
                     bg=C["root"], fg=C["text3"],
                     font=F["body"]).pack()
            return

        self._ana_info.config(text=f"Query: \"{query}\"  →  {desc}")

        try:
            rows = db_read(sql, params)
        except Exception as e:
            tk.Label(self._ana_inner,
                     text=f"Query error: {e}",
                     bg=C["root"], fg=C["rose"],
                     font=F["body"]).pack(pady=20)
            return

        # ── Result header ────────────────────────────
        hdr = tk.Frame(self._ana_inner, bg=C["purple"])
        hdr.pack(fill="x", padx=8, pady=(8, 4))
        tk.Label(hdr, text=f"  📊  {desc}  —  {len(rows)} row(s)",
                 bg=C["purple"], fg="white",
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=12, pady=8)

        # ── SQL shown ────────────────────────────────
        sql_f = tk.Frame(self._ana_inner, bg=C["card2"],
                         highlightthickness=1, highlightbackground=C["border"])
        sql_f.pack(fill="x", padx=8, pady=(0, 6))
        tk.Label(sql_f, text=f"  SQL: {sql[:120]}{'...' if len(sql)>120 else ''}",
                 bg=C["card2"], fg=C["text3"],
                 font=("Courier", 8)).pack(anchor="w", padx=8, pady=4)

        if not rows:
            tk.Label(self._ana_inner,
                     text="No records found.",
                     bg=C["root"], fg=C["text3"],
                     font=F["body"]).pack(pady=20)
            return

        # ── Results table ────────────────────────────
        tbl_wrap = tk.Frame(self._ana_inner, bg=C["root"])
        tbl_wrap.pack(fill="both", expand=True, padx=8, pady=4)
        tbl_wrap.rowconfigure(0, weight=1)
        tbl_wrap.columnconfigure(0, weight=1)

        # Get column names from cursor
        conn = __import__("sqlite3").connect("transport_system.db")
        conn.row_factory = __import__("sqlite3").Row
        cur = conn.execute(sql, params)
        col_names = [d[0].replace("_", " ").upper() for d in cur.description]
        conn.close()

        # Style
        s = ttk.Style()
        s.configure("NL.TV", background=C["row_a"], foreground=C["text"],
                    fieldbackground=C["row_a"], rowheight=28,
                    font=F["small"], borderwidth=0)
        s.configure("NL.TV.Heading", background="#f5f3ff",
                    foreground=C["purple"], font=F["label"],
                    relief="flat", padding=8)
        s.map("NL.TV", background=[("selected", C["sel"])],
              foreground=[("selected", C["purple"])])
        s.layout("NL.TV", [("Treeview.treearea", {"sticky": "nswe"})])

        tv = ttk.Treeview(tbl_wrap, columns=col_names,
                          show="headings", style="NL.TV",
                          height=min(len(rows), 15))
        for c in col_names:
            tv.heading(c, text=c)
            tv.column(c, width=max(100, len(c)*10), anchor="center", minwidth=60)
        tv.tag_configure("a", background=C["row_a"])
        tv.tag_configure("b", background=C["row_b"])

        ys = ttk.Scrollbar(tbl_wrap, orient="vertical", command=tv.yview)
        xs = ttk.Scrollbar(tbl_wrap, orient="horizontal", command=tv.xview)
        tv.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        tv.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")

        for n, row in enumerate(rows):
            tv.insert("", "end", values=tuple(row),
                      tags=("a" if n%2==0 else "b",))

    # ══════════════════════════════════════════════════
    #  BUS HEALTH SCORE
    # ══════════════════════════════════════════════════
    def _run_health_score(self):
        for w in self._ana_inner.winfo_children(): w.destroy()
        for w in self._ana_summary.winfo_children(): w.destroy()

        vno = self._health_ent.get().strip()
        if not vno:
            # Show all buses health scores
            self._run_fleet_health()
            return

        bus = db_read(
            "SELECT v_no,make,seating,steering,year_p,chasis,engine,"
            "permit_valid,insurance_valid,bus_value,ins_cover,fc_valid "
            "FROM bus_history WHERE v_no=?", (vno,))
        if not bus:
            tk.Label(self._ana_inner,
                     text=f"Vehicle '{vno}' not found in Bus History.",
                     bg=C["root"], fg=C["rose"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return

        score_data = self._calculate_health(bus[0])
        self._render_health_card(self._ana_inner, score_data, large=True)
        self._ana_info.config(
            text=f"Health score for Bus: {vno}")

    def _run_fleet_health(self):
        """Show health scores for all buses."""
        buses = db_read(
            "SELECT v_no,make,seating,steering,year_p,chasis,engine,"
            "permit_valid,insurance_valid,bus_value,ins_cover,fc_valid "
            "FROM bus_history ORDER BY v_no")
        if not buses:
            tk.Label(self._ana_inner,
                     text="No buses registered. Add buses in Bus History first.",
                     bg=C["root"], fg=C["text3"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return

        all_scores = [self._calculate_health(b) for b in buses]
        all_scores.sort(key=lambda x: x["score"])

        # Summary chips
        sf = tk.Frame(self._ana_summary, bg=C["root"])
        sf.pack(fill="x", padx=4, pady=6)
        good   = sum(1 for s in all_scores if s["status"] == "Good")
        avg    = sum(1 for s in all_scores if s["status"] == "Average")
        poor   = sum(1 for s in all_scores if s["status"] == "Poor")
        fleet_avg_score = round(sum(s["score"] for s in all_scores) / len(all_scores))
        for count, label, color in [
            (poor,   "Poor",    C["rose"]),
            (avg,    "Average", C["amber"]),
            (good,   "Good",    C["green"]),
            (fleet_avg_score, "Fleet Avg Score", C["purple"]),
        ]:
            chip = tk.Frame(sf, bg=color)
            chip.pack(side="left", padx=(0, 10))
            tk.Label(chip, text=f"  {count}  ", bg=color, fg="white",
                     font=("Segoe UI", 14, "bold")).pack(side="left")
            tk.Label(chip, text=f" {label}  ", bg=color, fg="white",
                     font=F["small"]).pack(side="left")

        self._ana_info.config(
            text=f"Fleet health — {len(all_scores)} buses — "
                 f"{datetime.now().strftime('%d %b %Y  %H:%M')}")

        for sd in all_scores:
            self._render_health_card(self._ana_inner, sd, large=False)

    def _calculate_health(self, bus_row):
        """
        Score 0-100 based on:
        - Age (30 pts)
        - Maintenance frequency (25 pts)
        - Total cost (20 pts)
        - Document validity (15 pts)
        - Mileage efficiency (10 pts)
        """
        vno   = bus_row[0]
        make  = bus_row[1] or ""
        year  = bus_row[4] or ""
        today = datetime.today()
        score = 100
        reasons = []
        deductions = []

        # ── 1. Age score (30 pts) ────────────────────
        age_score = 30
        age = 0
        if year:
            try:
                age = today.year - int(year)
                if age >= 15:
                    age_score = 0
                    deductions.append(("Age", -30,
                        f"Vehicle is {age} years old — very high wear risk"))
                elif age >= 12:
                    age_score = 8
                    deductions.append(("Age", -22,
                        f"Vehicle is {age} years old — high wear"))
                elif age >= 10:
                    age_score = 15
                    deductions.append(("Age", -15,
                        f"Vehicle is {age} years old — moderate wear"))
                elif age >= 7:
                    age_score = 22
                    deductions.append(("Age", -8,
                        f"Vehicle is {age} years old — some wear"))
                else:
                    reasons.append(f"Vehicle age {age} years — good condition")
            except ValueError:
                age_score = 20

        # ── 2. Maintenance frequency (25 pts) ────────
        svc_count = db_read(
            "SELECT COUNT(*) FROM maintenance WHERE v_no=?", (vno,))[0][0]
        last_svc = db_read(
            "SELECT date FROM maintenance WHERE v_no=? ORDER BY date DESC LIMIT 1",
            (vno,))
        days_since = None
        if last_svc and last_svc[0][0]:
            for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
                try:
                    d = datetime.strptime(last_svc[0][0], fmt)
                    days_since = (today - d).days
                    break
                except ValueError:
                    pass

        freq_score = 25
        if days_since is None:
            freq_score = 5
            deductions.append(("Maintenance", -20, "No maintenance records found"))
        elif days_since > 180:
            freq_score = 5
            deductions.append(("Maintenance", -20,
                f"Last service {days_since} days ago — severely overdue"))
        elif days_since > 90:
            freq_score = 12
            deductions.append(("Maintenance", -13,
                f"Last service {days_since} days ago — overdue"))
        elif days_since > 60:
            freq_score = 18
            deductions.append(("Maintenance", -7,
                f"Last service {days_since} days ago — due soon"))
        else:
            reasons.append(f"Recently serviced {days_since} days ago")

        # ── 3. Total cost (20 pts) ────────────────────
        total_cost = db_read(
            "SELECT SUM(CAST(amount AS REAL)) FROM maintenance WHERE v_no=?",
            (vno,))[0][0] or 0
        fleet_avg_cost = db_read("""
            SELECT AVG(total) FROM (
                SELECT SUM(CAST(amount AS REAL)) as total
                FROM maintenance GROUP BY v_no)""")[0][0] or 0

        cost_score = 20
        if fleet_avg_cost > 0:
            ratio = total_cost / fleet_avg_cost
            if ratio > 2.5:
                cost_score = 2
                deductions.append(("Cost", -18,
                    f"Total cost Rs.{total_cost:,.0f} is {ratio:.1f}x fleet average"))
            elif ratio > 1.8:
                cost_score = 8
                deductions.append(("Cost", -12,
                    f"Total cost Rs.{total_cost:,.0f} is above fleet average"))
            elif ratio > 1.3:
                cost_score = 14
                deductions.append(("Cost", -6,
                    f"Total cost Rs.{total_cost:,.0f} slightly above average"))
            else:
                reasons.append(f"Maintenance cost Rs.{total_cost:,.0f} is reasonable")

        # ── 4. Document validity (15 pts) ─────────────
        doc_score = 15
        doc_fields = [
            (bus_row[7],  "Permit"),
            (bus_row[8],  "Insurance"),
            (bus_row[11], "FC"),
        ]
        for val, label in doc_fields:
            if not val or not val.strip():
                doc_score -= 3
                deductions.append(("Documents", -3,
                    f"{label} date not recorded"))
                continue
            for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
                try:
                    exp = datetime.strptime(val.strip(), fmt)
                    diff = (exp - today).days
                    if diff < 0:
                        doc_score -= 5
                        deductions.append(("Documents", -5,
                            f"{label} EXPIRED {abs(diff)} days ago"))
                    elif diff <= 30:
                        doc_score -= 3
                        deductions.append(("Documents", -3,
                            f"{label} expires in {diff} days"))
                    else:
                        reasons.append(f"{label} valid till {val}")
                    break
                except ValueError:
                    pass

        # ── 5. Mileage efficiency (10 pts) ────────────
        avg_mil = db_read("""
            SELECT AVG(CAST(mileage AS REAL)) FROM bus_running
            WHERE v_no=? AND mileage IS NOT NULL AND mileage != ''""",
            (vno,))[0][0]
        mil_score = 10
        if avg_mil:
            if avg_mil < 4.0:
                mil_score = 0
                deductions.append(("Mileage", -10,
                    f"Very poor mileage {avg_mil:.1f} km/L"))
            elif avg_mil < 6.0:
                mil_score = 4
                deductions.append(("Mileage", -6,
                    f"Below average mileage {avg_mil:.1f} km/L"))
            elif avg_mil >= 8.0:
                reasons.append(f"Excellent mileage {avg_mil:.1f} km/L")
            else:
                reasons.append(f"Acceptable mileage {avg_mil:.1f} km/L")
        else:
            mil_score = 5
            deductions.append(("Mileage", -5, "No trip logs recorded"))

        # ── Final score ───────────────────────────────
        final = max(0, min(100,
            age_score + freq_score + cost_score + doc_score + mil_score))

        if final >= 75:
            status = "Good"
            status_color = C["green"]
        elif final >= 45:
            status = "Average"
            status_color = C["amber"]
        else:
            status = "Poor"
            status_color = C["rose"]

        return {
            "vno":           vno,
            "make":          make,
            "year":          year,
            "age":           age,
            "score":         final,
            "status":        status,
            "status_color":  status_color,
            "svc_count":     svc_count,
            "total_cost":    total_cost,
            "days_since":    days_since,
            "avg_mileage":   round(avg_mil, 1) if avg_mil else None,
            "deductions":    deductions,
            "reasons":       reasons,
            "breakdown": {
                "Age":       age_score,
                "Frequency": freq_score,
                "Cost":      cost_score,
                "Documents": doc_score,
                "Mileage":   mil_score,
            }
        }

    def _render_health_card(self, parent, sd, large=False):
        col   = sd["status_color"]
        score = sd["score"]
        bg    = {"Good": "#f0fdf4", "Average": "#fffbeb",
                 "Poor": "#fff5f5"}.get(sd["status"], C["card2"])

        cf = tk.Frame(parent, bg=bg,
                      highlightthickness=1, highlightbackground=col)
        cf.pack(fill="x", padx=8, pady=5)
        tk.Frame(cf, bg=col, width=6).pack(side="left", fill="y")
        body = tk.Frame(cf, bg=bg)
        body.pack(side="left", fill="both", expand=True, padx=14, pady=10)

        # Top row — bus info + score
        top = tk.Frame(body, bg=bg)
        top.pack(fill="x")

        left_info = tk.Frame(top, bg=bg)
        left_info.pack(side="left")
        tk.Label(left_info, text=f"🚌  {sd['vno']}",
                 bg=bg, fg=col,
                 font=("Segoe UI", 12 if large else 10, "bold")).pack(anchor="w")
        if sd["make"] or sd["year"]:
            tk.Label(left_info,
                     text=f"  {sd['make']}  {sd['year']}  "
                          f"({'Age: '+str(sd['age'])+' yrs' if sd['age'] else ''})",
                     bg=bg, fg=C["text3"], font=F["small"]).pack(anchor="w")

        # Score circle (visual)
        score_f = tk.Frame(top, bg=bg)
        score_f.pack(side="right", padx=8)
        tk.Label(score_f, text=str(score),
                 bg=col, fg="white",
                 font=("Segoe UI", 20 if large else 16, "bold"),
                 width=4, relief="flat").pack()
        tk.Label(score_f, text=f"/ 100", bg=bg, fg=C["text3"],
                 font=F["micro"]).pack()
        tk.Label(score_f, text=sd["status"], bg=col, fg="white",
                 font=("Segoe UI", 8, "bold")).pack(fill="x")

        # Score breakdown bar
        bar_f = tk.Frame(body, bg=bg)
        bar_f.pack(fill="x", pady=(6, 4))
        tk.Label(bar_f, text="Score Breakdown:", bg=bg,
                 fg=C["text3"], font=F["label"]).pack(anchor="w")
        breakdown_row = tk.Frame(bar_f, bg=bg)
        breakdown_row.pack(fill="x", pady=(2, 0))
        max_pts = {"Age": 30, "Frequency": 25, "Cost": 20,
                   "Documents": 15, "Mileage": 10}
        for cat, pts in sd["breakdown"].items():
            mx = max_pts.get(cat, 10)
            pct = pts / mx if mx > 0 else 0
            b_col = C["green"] if pct >= 0.7 else C["amber"] if pct >= 0.4 else C["rose"]
            box = tk.Frame(breakdown_row, bg=C["card2"],
                           highlightthickness=1, highlightbackground=C["border"])
            box.pack(side="left", padx=(0, 6))
            tk.Label(box, text=f"  {pts}/{mx}  ", bg=b_col, fg="white",
                     font=("Segoe UI", 8, "bold")).pack()
            tk.Label(box, text=f"  {cat}  ", bg=C["card2"],
                     fg=C["text3"], font=F["micro"]).pack()

        if large or sd["status"] != "Good":
            # Deductions
            if sd["deductions"]:
                tk.Label(body, text="Issues:", bg=bg,
                         fg=C["text3"], font=F["label"]).pack(anchor="w", pady=(4, 0))
                for cat, pts, msg in sd["deductions"]:
                    r = tk.Frame(body, bg=bg)
                    r.pack(fill="x", pady=1)
                    tk.Label(r, text=f"  {pts}", bg=bg, fg=C["rose"],
                             font=("Segoe UI", 8, "bold"), width=5).pack(side="left")
                    tk.Label(r, text=f"  {msg}", bg=bg, fg=C["text"],
                             font=F["small"]).pack(side="left")

            # Positives
            if sd["reasons"]:
                tk.Label(body, text="Positives:", bg=bg,
                         fg=C["text3"], font=F["label"]).pack(anchor="w", pady=(4, 0))
                for reason in sd["reasons"]:
                    r = tk.Frame(body, bg=bg)
                    r.pack(fill="x", pady=1)
                    tk.Label(r, text="  ✓", bg=bg, fg=C["green"],
                             font=F["small"]).pack(side="left")
                    tk.Label(r, text=f"  {reason}", bg=bg, fg=C["text"],
                             font=F["small"]).pack(side="left")

        # Continue or Replace button — always shown
        btn_row = tk.Frame(body, bg=bg)
        btn_row.pack(fill="x", pady=(8, 0))
        dec_col = (C["rose"] if sd["score"] < 45
                   else C["amber"] if sd["score"] < 75
                   else C["green"])
        Btn(btn_row, "⚖  Continue or Replace?",
            lambda s=sd: self._show_decision_popup(s),
            bg=dec_col, fg="white").pack(side="left")

    # ══════════════════════════════════════════════════
    #  CONTINUE OR REPLACE DECISION
    # ══════════════════════════════════════════════════
    def _decision_logic(self, sd):
        """Generate Continue/Replace decision with reasons."""
        score  = sd["score"]
        age    = sd["age"]
        cost   = sd["total_cost"]
        vno    = sd["vno"]

        # Fleet average cost
        fleet_avg = db_read("""
            SELECT AVG(total) FROM (
                SELECT SUM(CAST(amount AS REAL)) as total
                FROM maintenance GROUP BY v_no)""")[0][0] or 0

        # Estimated bus value (from bus_history)
        bus_val_row = db_read(
            "SELECT bus_value FROM bus_history WHERE v_no=?", (vno,))
        bus_value = 0
        if bus_val_row and bus_val_row[0][0]:
            try: bus_value = float(bus_val_row[0][0])
            except ValueError: pass

        # Service count
        svc_count = sd["svc_count"]

        # Most frequent service
        top_svc = db_read("""
            SELECT service_type, COUNT(*) as cnt
            FROM maintenance WHERE v_no=?
            GROUP BY service_type ORDER BY cnt DESC LIMIT 1""", (vno,))
        top_svc_name  = top_svc[0][0] if top_svc else "—"
        top_svc_count = top_svc[0][1] if top_svc else 0

        # Decision
        reasons_for_replace = []
        reasons_for_continue = []

        if age >= 15:
            reasons_for_replace.append(
                f"Vehicle is {age} years old — beyond typical service life")
        elif age >= 12:
            reasons_for_replace.append(
                f"Vehicle is {age} years old — approaching end of service life")
        else:
            reasons_for_continue.append(
                f"Vehicle age {age} years — still within service life")

        if fleet_avg > 0 and cost > fleet_avg * 2:
            reasons_for_replace.append(
                f"Total maintenance cost Rs.{cost:,.0f} is "
                f"{cost/fleet_avg:.1f}x fleet average — not cost-effective")
        elif cost > 0:
            reasons_for_continue.append(
                f"Maintenance cost Rs.{cost:,.0f} is within acceptable range")

        if bus_value > 0 and cost > bus_value * 0.6:
            reasons_for_replace.append(
                f"Maintenance cost (Rs.{cost:,.0f}) exceeds 60% of "
                f"bus value (Rs.{bus_value:,.0f}) — replacement is better ROI")
        elif bus_value > 0:
            reasons_for_continue.append(
                f"Maintenance cost is below 60% of bus value — repair still viable")

        if svc_count > 12:
            reasons_for_replace.append(
                f"High service frequency ({svc_count} services) — "
                "indicates systemic wear")
        elif svc_count > 0:
            reasons_for_continue.append(
                f"Service frequency ({svc_count} services) is manageable")

        if top_svc_count >= 4:
            reasons_for_replace.append(
                f"'{top_svc_name}' repeated {top_svc_count} times — "
                "recurring fault not resolved")
        elif top_svc_count > 0:
            reasons_for_continue.append(
                f"No single service type is excessively repeated")

        if sd["avg_mileage"] and sd["avg_mileage"] < 4.0:
            reasons_for_replace.append(
                f"Very poor mileage {sd['avg_mileage']} km/L — "
                "engine efficiency severely degraded")
        elif sd["avg_mileage"] and sd["avg_mileage"] >= 7.0:
            reasons_for_continue.append(
                f"Good mileage {sd['avg_mileage']} km/L — engine performing well")

        # Final decision
        replace_weight = len(reasons_for_replace) * 2 + (
            3 if score < 35 else 1 if score < 50 else 0)
        continue_weight = len(reasons_for_continue) + (
            3 if score >= 75 else 1 if score >= 55 else 0)

        if replace_weight > continue_weight or score < 35:
            decision = "REPLACE"
            dec_color = C["rose"]
            summary = (f"Bus {vno} has a health score of {score}/100. "
                       f"Based on age, cost and maintenance pattern, "
                       f"replacement is recommended.")
        elif score < 55 or replace_weight == continue_weight:
            decision = "EVALUATE"
            dec_color = C["amber"]
            summary = (f"Bus {vno} has a health score of {score}/100. "
                       f"A full mechanical assessment is recommended "
                       f"before the next major repair.")
        else:
            decision = "CONTINUE"
            dec_color = C["green"]
            summary = (f"Bus {vno} has a health score of {score}/100. "
                       f"The vehicle is in acceptable condition — "
                       f"continue with regular maintenance.")

        return {
            "decision":         decision,
            "dec_color":        dec_color,
            "summary":          summary,
            "replace_reasons":  reasons_for_replace,
            "continue_reasons": reasons_for_continue,
            "top_svc":          top_svc_name,
            "top_svc_count":    top_svc_count,
            "bus_value":        bus_value,
            "fleet_avg":        fleet_avg,
        }

    def _show_decision_popup(self, sd):
        dec = self._decision_logic(sd)

        win = tk.Toplevel(self.root)
        win.title(f"Decision — Bus {sd['vno']}")
        win.geometry("620x580")
        win.configure(bg=C["root"])
        win.resizable(False, False)
        win.grab_set()

        # Top accent
        tk.Frame(win, bg=dec["dec_color"], height=5).pack(fill="x")

        # Header
        hdr = tk.Frame(win, bg=C["topbar"])
        hdr.pack(fill="x")
        tk.Label(hdr, text=f"⚖  Continue or Replace — Bus {sd['vno']}",
                 bg=C["topbar"], fg=C["text"],
                 font=("Segoe UI", 12, "bold")).pack(side="left", padx=20, pady=12)
        tk.Label(hdr,
                 text=datetime.now().strftime("%d %b %Y"),
                 bg=C["topbar"], fg=C["text3"],
                 font=F["micro"]).pack(side="right", padx=20)

        body = tk.Frame(win, bg=C["root"])
        body.pack(fill="both", expand=True, padx=20, pady=16)

        # ── Decision banner ──────────────────────────
        banner = tk.Frame(body, bg=dec["dec_color"])
        banner.pack(fill="x", pady=(0, 12))
        icon = {"CONTINUE": "✅", "EVALUATE": "⚠", "REPLACE": "🚨"}.get(
            dec["decision"], "•")
        tk.Label(banner,
                 text=f"  {icon}  DECISION:  {dec['decision']}",
                 bg=dec["dec_color"], fg="white",
                 font=("Segoe UI", 16, "bold")).pack(side="left", padx=20, pady=14)
        tk.Label(banner,
                 text=f"  Score: {sd['score']}/100  ({sd['status']})  ",
                 bg=dec["dec_color"], fg="white",
                 font=F["body"]).pack(side="right", padx=16)

        # ── Summary ──────────────────────────────────
        tk.Label(body, text=dec["summary"],
                 bg=C["root"], fg=C["text"],
                 font=F["body"], wraplength=560,
                 justify="left").pack(anchor="w", pady=(0, 10))

        # ── Key stats ────────────────────────────────
        stats_f = tk.Frame(body, bg=C["card"],
                           highlightthickness=1, highlightbackground=C["border"])
        stats_f.pack(fill="x", pady=(0, 10))
        stats_inner = tk.Frame(stats_f, bg=C["card"])
        stats_inner.pack(fill="x", padx=16, pady=10)
        for label, val, col in [
            ("Health Score",     f"{sd['score']}/100",
             dec["dec_color"]),
            ("Vehicle Age",      f"{sd['age']} years",
             C["amber"] if sd["age"] >= 10 else C["green"]),
            ("Total Maint. Cost",f"Rs. {sd['total_cost']:,.0f}",
             C["rose"] if sd["total_cost"] > dec["fleet_avg"]*1.5 else C["text"]),
            ("Services Done",    str(sd["svc_count"]),  C["blue"]),
            ("Top Issue",        f"{dec['top_svc']} x{dec['top_svc_count']}",
             C["amber"]),
            ("Avg Mileage",
             f"{sd['avg_mileage']} km/L" if sd["avg_mileage"] else "—",
             C["green"] if sd["avg_mileage"] and sd["avg_mileage"] >= 7 else C["amber"]),
        ]:
            box = tk.Frame(stats_inner, bg=C["card2"],
                           highlightthickness=1, highlightbackground=C["border"])
            box.pack(side="left", padx=(0, 8))
            tk.Label(box, text=f"  {val}  ", bg=C["card2"], fg=col,
                     font=("Segoe UI", 9, "bold")).pack()
            tk.Label(box, text=f"  {label}  ", bg=C["card2"],
                     fg=C["text3"], font=F["micro"]).pack()

        # ── Reasons ──────────────────────────────────
        two_col = tk.Frame(body, bg=C["root"])
        two_col.pack(fill="x", pady=(0, 10))
        two_col.columnconfigure(0, weight=1)
        two_col.columnconfigure(1, weight=1)

        def reason_box(parent, col_idx, title, items, color):
            f = tk.Frame(parent, bg=C["card"],
                         highlightthickness=1, highlightbackground=color)
            f.grid(row=0, column=col_idx, sticky="nsew",
                   padx=(0 if col_idx == 0 else 6, 0))
            tk.Frame(f, bg=color, height=3).pack(fill="x")
            tk.Label(f, text=f"  {title}", bg=C["card"], fg=color,
                     font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=8, pady=4)
            for item in items or ["None identified"]:
                r = tk.Frame(f, bg=C["card"])
                r.pack(fill="x", padx=8, pady=1)
                tk.Label(r, text="•", bg=C["card"], fg=color,
                         font=F["small"]).pack(side="left")
                tk.Label(r, text=f"  {item}", bg=C["card"],
                         fg=C["text"], font=F["micro"],
                         wraplength=240, justify="left").pack(side="left")
            tk.Frame(f, height=6, bg=C["card"]).pack()

        reason_box(two_col, 0, "Reasons to Replace",
                   dec["replace_reasons"], C["rose"])
        reason_box(two_col, 1, "Reasons to Continue",
                   dec["continue_reasons"], C["green"])

        # ── Buttons ──────────────────────────────────
        btn_f = tk.Frame(body, bg=C["root"])
        btn_f.pack(fill="x", pady=(8, 0))
        Btn(btn_f, "⬇  Download PDF Report",
            lambda: self._decision_pdf(sd, dec, win),
            bg=C["purple"]).pack(side="left", padx=(0, 10))
        Btn(btn_f, "✕  Close", win.destroy,
            bg=C["rose"]).pack(side="right")

    def _decision_pdf(self, sd, dec, parent_win=None):
        fname = (f"Decision_{sd['vno']}_"
                 f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf")
        fpath = os.path.join(os.getcwd(), fname)

        from reportlab.platypus import (SimpleDocTemplate, Paragraph,
                                         Spacer, Table, TableStyle,
                                         HRFlowable)
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors as RC
        from reportlab.lib.units import cm
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.enums import TA_CENTER, TA_LEFT

        doc = SimpleDocTemplate(fpath, pagesize=A4,
                                rightMargin=2*cm, leftMargin=2*cm,
                                topMargin=2*cm, bottomMargin=2*cm)
        W = 17 * cm
        story = []

        def ps(name, size, bold=False, color="#1e293b",
               align=TA_LEFT, sa=6):
            return ParagraphStyle(name, fontSize=size,
                fontName="Helvetica-Bold" if bold else "Helvetica",
                textColor=RC.HexColor(color),
                alignment=align, spaceAfter=sa, leading=size*1.4)

        dec_hex = {"CONTINUE": "#10b981",
                   "EVALUATE": "#f59e0b",
                   "REPLACE":  "#f43f5e"}.get(dec["decision"], "#7c3aed")

        # ── Cover ────────────────────────────────────
        story.append(Paragraph("AKDDR TRUST",
            ps("t", 18, True, "#7c3aed", TA_CENTER, 2)))
        story.append(Paragraph("Bus Continue or Replace Decision Report",
            ps("s", 10, False, "#64748b", TA_CENTER, 4)))
        story.append(HRFlowable(width=W, thickness=2,
                                color=RC.HexColor("#7c3aed")))
        story.append(Spacer(1, 0.3*cm))

        # Decision banner table
        dec_icon = {"CONTINUE":"✓ CONTINUE","EVALUATE":"! EVALUATE",
                    "REPLACE":"X REPLACE"}.get(dec["decision"], dec["decision"])
        dt = Table([[Paragraph(dec_icon,
                               ps("d", 16, True, "#ffffff", TA_CENTER, 0)),
                     Paragraph(f"Health Score: {sd['score']}/100  ({sd['status']})",
                               ps("ds", 11, True, "#ffffff", TA_LEFT, 0))]],
                   colWidths=[5*cm, 12*cm])
        dt.setStyle(TableStyle([
            ("BACKGROUND", (0,0),(-1,-1), RC.HexColor(dec_hex)),
            ("TOPPADDING",    (0,0),(-1,-1), 12),
            ("BOTTOMPADDING", (0,0),(-1,-1), 12),
            ("LEFTPADDING",   (0,0),(-1,-1), 12),
            ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ]))
        story.append(dt)
        story.append(Spacer(1, 0.4*cm))

        # ── Vehicle details ──────────────────────────
        bus = db_read(
            "SELECT v_no,make,seating,steering,year_p,chasis,engine,"
            "permit_valid,insurance_valid,bus_value,ins_cover,fc_valid "
            "FROM bus_history WHERE v_no=?", (sd["vno"],))
        if bus:
            b = bus[0]
            veh_data = [
                ["Vehicle No", b[0], "Make", b[1] or "—"],
                ["Year", b[4] or "—", "Age", f"{sd['age']} years"],
                ["Seating", b[2] or "—", "Engine No", b[6] or "—"],
                ["Permit Valid", b[7] or "—", "Insurance", b[8] or "—"],
                ["FC Valid", b[11] or "—", "Bus Value",
                 f"Rs.{dec['bus_value']:,.0f}" if dec["bus_value"] else "—"],
            ]
            vt = Table(veh_data, colWidths=[3.5*cm, 5*cm, 3.5*cm, 5*cm])
            vt.setStyle(TableStyle([
                ("BACKGROUND", (0,0),(0,-1), RC.HexColor("#f5f3ff")),
                ("BACKGROUND", (2,0),(2,-1), RC.HexColor("#f5f3ff")),
                ("TEXTCOLOR",  (0,0),(0,-1), RC.HexColor("#7c3aed")),
                ("TEXTCOLOR",  (2,0),(2,-1), RC.HexColor("#7c3aed")),
                ("FONTNAME",   (0,0),(0,-1), "Helvetica-Bold"),
                ("FONTNAME",   (2,0),(2,-1), "Helvetica-Bold"),
                ("FONTSIZE",   (0,0),(-1,-1), 9),
                ("GRID",       (0,0),(-1,-1), 0.3, RC.HexColor("#e2e8f0")),
                ("TOPPADDING", (0,0),(-1,-1), 5),
                ("BOTTOMPADDING",(0,0),(-1,-1), 5),
                ("LEFTPADDING",(0,0),(-1,-1), 8),
            ]))
            story.append(Paragraph("VEHICLE DETAILS",
                ps("vh", 10, True, "#7c3aed", TA_LEFT, 4)))
            story.append(vt)
            story.append(Spacer(1, 0.3*cm))

        # ── Cost analysis ────────────────────────────
        story.append(Paragraph("COST ANALYSIS",
            ps("ca", 10, True, "#7c3aed", TA_LEFT, 4)))
        svc_breakdown = db_read("""
            SELECT service_type, COUNT(*) as cnt,
                   SUM(CAST(amount AS REAL)) as total,
                   AVG(CAST(amount AS REAL)) as avg
            FROM maintenance WHERE v_no=?
            GROUP BY service_type ORDER BY total DESC""", (sd["vno"],))

        cost_data = [["Service Type", "Count", "Total (Rs.)", "Avg (Rs.)"]]
        for r in svc_breakdown:
            cost_data.append([r[0], str(r[1]),
                              f"{r[2]:,.0f}" if r[2] else "0",
                              f"{r[3]:,.0f}" if r[3] else "0"])
        cost_data.append(["TOTAL", str(sd["svc_count"]),
                          f"{sd['total_cost']:,.0f}", "—"])

        ct = Table(cost_data, colWidths=[7*cm, 2.5*cm, 4*cm, 3.5*cm])
        ct.setStyle(TableStyle([
            ("BACKGROUND",    (0,0),(-1,0),  RC.HexColor("#f5f3ff")),
            ("TEXTCOLOR",     (0,0),(-1,0),  RC.HexColor("#7c3aed")),
            ("FONTNAME",      (0,0),(-1,0),  "Helvetica-Bold"),
            ("BACKGROUND",    (0,-1),(-1,-1),RC.HexColor("#f0fdf4")),
            ("TEXTCOLOR",     (0,-1),(-1,-1),RC.HexColor("#10b981")),
            ("FONTNAME",      (0,-1),(-1,-1),"Helvetica-Bold"),
            ("FONTSIZE",      (0,0),(-1,-1), 9),
            ("ALIGN",         (1,0),(-1,-1), "CENTER"),
            ("ROWBACKGROUNDS",(0,1),(-1,-2),
             [RC.HexColor("#f8fafc"), RC.HexColor("#ffffff")]),
            ("GRID",          (0,0),(-1,-1), 0.3, RC.HexColor("#e2e8f0")),
            ("TOPPADDING",    (0,0),(-1,-1), 5),
            ("BOTTOMPADDING", (0,0),(-1,-1), 5),
            ("LEFTPADDING",   (0,0),(-1,-1), 8),
        ]))
        story.append(ct)
        story.append(Spacer(1, 0.3*cm))

        # ── Score breakdown ──────────────────────────
        story.append(Paragraph("HEALTH SCORE BREAKDOWN",
            ps("sb", 10, True, "#7c3aed", TA_LEFT, 4)))
        max_pts = {"Age":30,"Frequency":25,"Cost":20,"Documents":15,"Mileage":10}
        sc_data = [["Category", "Score", "Max", "Status"]]
        for cat, pts in sd["breakdown"].items():
            mx  = max_pts.get(cat, 10)
            pct = pts/mx if mx > 0 else 0
            sts = "Good" if pct >= 0.7 else "Average" if pct >= 0.4 else "Poor"
            sc_data.append([cat, str(pts), str(mx), sts])
        sc_data.append(["TOTAL", str(sd["score"]), "100", sd["status"]])

        sct = Table(sc_data, colWidths=[6*cm, 3*cm, 3*cm, 5*cm])
        sct.setStyle(TableStyle([
            ("BACKGROUND",    (0,0),(-1,0),  RC.HexColor("#f5f3ff")),
            ("TEXTCOLOR",     (0,0),(-1,0),  RC.HexColor("#7c3aed")),
            ("FONTNAME",      (0,0),(-1,0),  "Helvetica-Bold"),
            ("BACKGROUND",    (0,-1),(-1,-1),RC.HexColor(dec_hex+"22")),
            ("FONTNAME",      (0,-1),(-1,-1),"Helvetica-Bold"),
            ("FONTSIZE",      (0,0),(-1,-1), 9),
            ("ALIGN",         (1,0),(-1,-1), "CENTER"),
            ("ROWBACKGROUNDS",(0,1),(-1,-2),
             [RC.HexColor("#f8fafc"), RC.HexColor("#ffffff")]),
            ("GRID",          (0,0),(-1,-1), 0.3, RC.HexColor("#e2e8f0")),
            ("TOPPADDING",    (0,0),(-1,-1), 5),
            ("BOTTOMPADDING", (0,0),(-1,-1), 5),
            ("LEFTPADDING",   (0,0),(-1,-1), 8),
        ]))
        story.append(sct)
        story.append(Spacer(1, 0.3*cm))

        # ── Reasons ──────────────────────────────────
        if dec["replace_reasons"] or dec["continue_reasons"]:
            story.append(Paragraph("ANALYSIS REASONS",
                ps("ar", 10, True, "#7c3aed", TA_LEFT, 4)))
            reasons_data = [["Reasons to Replace", "Reasons to Continue"]]
            max_len = max(len(dec["replace_reasons"]),
                         len(dec["continue_reasons"]), 1)
            for i in range(max_len):
                r_txt = dec["replace_reasons"][i] if i < len(
                    dec["replace_reasons"]) else ""
                c_txt = dec["continue_reasons"][i] if i < len(
                    dec["continue_reasons"]) else ""
                reasons_data.append([
                    Paragraph(f"• {r_txt}" if r_txt else "",
                              ps("rr", 8, False, "#f43f5e", TA_LEFT, 0)),
                    Paragraph(f"• {c_txt}" if c_txt else "",
                              ps("rc", 8, False, "#10b981", TA_LEFT, 0)),
                ])
            rt = Table(reasons_data, colWidths=[8.5*cm, 8.5*cm])
            rt.setStyle(TableStyle([
                ("BACKGROUND",    (0,0),(-1,0),  RC.HexColor("#f8fafc")),
                ("FONTNAME",      (0,0),(-1,0),  "Helvetica-Bold"),
                ("FONTSIZE",      (0,0),(-1,0),  9),
                ("GRID",          (0,0),(-1,-1), 0.3, RC.HexColor("#e2e8f0")),
                ("TOPPADDING",    (0,0),(-1,-1), 5),
                ("BOTTOMPADDING", (0,0),(-1,-1), 5),
                ("LEFTPADDING",   (0,0),(-1,-1), 8),
                ("VALIGN",        (0,0),(-1,-1), "TOP"),
            ]))
            story.append(rt)
            story.append(Spacer(1, 0.3*cm))

        # ── Final recommendation ─────────────────────
        story.append(Paragraph("FINAL RECOMMENDATION",
            ps("fr", 10, True, "#7c3aed", TA_LEFT, 4)))
        rec_t = Table([[Paragraph(dec["summary"],
                                  ps("rs", 10, False, "#ffffff", TA_LEFT, 0))]],
                      colWidths=[W])
        rec_t.setStyle(TableStyle([
            ("BACKGROUND",    (0,0),(-1,-1), RC.HexColor(dec_hex)),
            ("TOPPADDING",    (0,0),(-1,-1), 12),
            ("BOTTOMPADDING", (0,0),(-1,-1), 12),
            ("LEFTPADDING",   (0,0),(-1,-1), 14),
        ]))
        story.append(rec_t)
        story.append(Spacer(1, 0.5*cm))

        # ── Footer ───────────────────────────────────
        story.append(HRFlowable(width=W, thickness=1,
                                color=RC.HexColor("#e2e8f0")))
        story.append(Spacer(1, 0.2*cm))
        story.append(Paragraph(
            f"AKDDR TRUST Transport Management System  |  "
            f"Bus: {sd['vno']}  |  "
            f"Generated: {datetime.now().strftime('%d %B %Y  %H:%M')}  |  "
            f"Prepared by: {self.username}  |  Confidential",
            ps("ft", 7, False, "#94a3b8", TA_CENTER, 0)))

        doc.build(story)
        try:
            if sys.platform == "win32": os.startfile(fpath)
            elif sys.platform == "darwin": subprocess.call(["open", fpath])
            else: subprocess.call(["xdg-open", fpath])
        except Exception: pass
        messagebox.showinfo("Report Saved", f"PDF saved:\n{fpath}")
        if parent_win:
            parent_win.destroy()

    # ══════════════════════════════════════════════════
    #  NEXT SERVICE PREDICTOR
    # ══════════════════════════════════════════════════
    def _run_next_service(self):
        for w in self._ana_inner.winfo_children(): w.destroy()
        for w in self._ana_summary.winfo_children(): w.destroy()

        vno = self._ns_ent.get().strip()
        if not vno:
            tk.Label(self._ana_inner,
                     text="Enter a Vehicle Number above.",
                     bg=C["root"], fg=C["text3"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return

        # Check bus exists
        bus = db_read("SELECT v_no,make,year_p FROM bus_history WHERE v_no=?",
                      (vno,))
        if not bus:
            tk.Label(self._ana_inner,
                     text=f"Vehicle '{vno}' not found in Bus History.",
                     bg=C["root"], fg=C["rose"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return

        predictions = self._predict_next_service(vno)
        make = bus[0][1] or ""
        year = bus[0][2] or ""

        self._ana_info.config(
            text=f"Next service prediction for Bus: {vno}  ({make})")

        # ── Header ───────────────────────────────────
        hdr = tk.Frame(self._ana_inner, bg=C["purple"])
        hdr.pack(fill="x", padx=8, pady=(8, 6))
        tk.Label(hdr, text=f"  🔮  Next Service Prediction  —  Bus {vno}",
                 bg=C["purple"], fg="white",
                 font=("Segoe UI", 11, "bold")).pack(side="left", padx=16, pady=10)
        tk.Label(hdr, text=f"  {make}  {year}  ",
                 bg=C["purple"], fg="#e0d4ff",
                 font=F["body"]).pack(side="right", padx=16)

        # ── Summary chips ────────────────────────────
        sf = tk.Frame(self._ana_summary, bg=C["root"])
        sf.pack(fill="x", padx=4, pady=6)
        overdue = sum(1 for p in predictions if p["status"] == "OVERDUE")
        due_soon = sum(1 for p in predictions if p["status"] == "DUE SOON")
        upcoming = sum(1 for p in predictions if p["status"] == "UPCOMING")
        for count, label, color in [
            (overdue,  "Overdue",   C["rose"]),
            (due_soon, "Due Soon",  C["amber"]),
            (upcoming, "Upcoming",  C["blue"]),
            (len(predictions), "Total Predicted", C["purple"]),
        ]:
            chip = tk.Frame(sf, bg=color)
            chip.pack(side="left", padx=(0, 10))
            tk.Label(chip, text=f"  {count}  ", bg=color, fg="white",
                     font=("Segoe UI", 14, "bold")).pack(side="left")
            tk.Label(chip, text=f" {label}  ", bg=color, fg="white",
                     font=F["small"]).pack(side="left")

        if not predictions:
            tk.Label(self._ana_inner,
                     text="Not enough service history to make predictions. "
                          "Add more maintenance records.",
                     bg=C["root"], fg=C["text3"],
                     font=F["body"]).pack(pady=30)
            return

        # ── Prediction cards ─────────────────────────
        status_meta = {
            "OVERDUE":  (C["rose"],  "#fff5f5", "🚨"),
            "DUE SOON": (C["amber"], "#fffbeb", "⚠"),
            "UPCOMING": (C["blue"],  "#eff6ff", "📅"),
            "SCHEDULED":(C["green"], "#f0fdf4", "✅"),
        }

        for p in sorted(predictions,
                        key=lambda x: ["OVERDUE","DUE SOON",
                                       "UPCOMING","SCHEDULED"].index(
                            x.get("status","SCHEDULED"))):
            col, bg, icon = status_meta.get(
                p["status"], (C["text2"], C["card2"], "•"))

            cf = tk.Frame(self._ana_inner, bg=bg,
                          highlightthickness=1, highlightbackground=col)
            cf.pack(fill="x", padx=8, pady=4)
            tk.Frame(cf, bg=col, width=5).pack(side="left", fill="y")
            body = tk.Frame(cf, bg=bg)
            body.pack(side="left", fill="both", expand=True, padx=14, pady=10)

            # Top row
            top_r = tk.Frame(body, bg=bg)
            top_r.pack(fill="x")
            tk.Label(top_r, text=f"{icon}  {p['service_type']}",
                     bg=bg, fg=col,
                     font=("Segoe UI", 10, "bold")).pack(side="left")
            tk.Label(top_r, text=f"  {p['status']}  ",
                     bg=col, fg="white",
                     font=("Segoe UI", 8, "bold")).pack(side="left", padx=8)
            if p.get("predicted_date"):
                tk.Label(top_r,
                         text=f"Predicted: {p['predicted_date']}  ",
                         bg=bg, fg=C["text3"],
                         font=F["micro"]).pack(side="right")

            # Stats row
            stats_r = tk.Frame(body, bg=bg)
            stats_r.pack(fill="x", pady=(6, 4))
            for label, val in [
                ("Last Done",       p.get("last_date", "Never")),
                ("Times Done",      str(p.get("count", 0))),
                ("Avg Interval",    p.get("avg_interval_str", "—")),
                ("Expected Cost",   p.get("expected_cost_str", "—")),
                ("Days Since Last", p.get("days_since_str", "—")),
            ]:
                box = tk.Frame(stats_r, bg=C["card2"],
                               highlightthickness=1,
                               highlightbackground=C["border"])
                box.pack(side="left", padx=(0, 8))
                tk.Label(box, text=f"  {val}  ", bg=C["card2"],
                         fg=col, font=("Segoe UI", 9, "bold")).pack()
                tk.Label(box, text=f"  {label}  ", bg=C["card2"],
                         fg=C["text3"], font=F["micro"]).pack()

            # Recommendation
            if p.get("recommendation"):
                tk.Label(body, text=f"  💡  {p['recommendation']}",
                         bg=bg, fg=C["text"],
                         font=F["small"]).pack(anchor="w")

    def _predict_next_service(self, vno):
        """Predict next services based on historical intervals."""
        today = datetime.today()
        predictions = []

        # Get all service types for this vehicle
        svc_types = db_read("""
            SELECT DISTINCT service_type FROM maintenance
            WHERE v_no=? AND service_type IS NOT NULL
            ORDER BY service_type""", (vno,))

        for svc_row in svc_types:
            stype = svc_row[0]

            # Get all dates for this service type, sorted
            records = db_read("""
                SELECT date, CAST(amount AS REAL) as amt
                FROM maintenance
                WHERE v_no=? AND service_type=?
                AND date IS NOT NULL AND date != ''
                ORDER BY date ASC""", (vno, stype))

            if not records:
                continue

            # Parse dates
            parsed = []
            for r in records:
                for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
                    try:
                        parsed.append((datetime.strptime(r[0], fmt), r[1] or 0))
                        break
                    except ValueError:
                        pass

            if not parsed:
                continue

            count = len(parsed)
            last_date, last_amt = parsed[-1]
            days_since = (today - last_date).days
            amounts = [p[1] for p in parsed if p[1] > 0]
            avg_cost = sum(amounts) / len(amounts) if amounts else 0

            # Calculate average interval between services
            avg_interval = None
            if count >= 2:
                intervals = []
                for i in range(1, len(parsed)):
                    diff = (parsed[i][0] - parsed[i-1][0]).days
                    if diff > 0:
                        intervals.append(diff)
                if intervals:
                    avg_interval = sum(intervals) / len(intervals)

            # Predict next date
            predicted_date = None
            days_until = None
            if avg_interval:
                predicted_dt = last_date + __import__("datetime").timedelta(
                    days=avg_interval)
                predicted_date = predicted_dt.strftime("%d-%m-%Y")
                days_until = (predicted_dt - today).days

            # Determine status
            if days_since > (avg_interval or 90) * 1.2:
                status = "OVERDUE"
            elif days_until is not None and days_until <= 30:
                status = "DUE SOON"
            elif days_until is not None and days_until <= 90:
                status = "UPCOMING"
            else:
                status = "SCHEDULED"

            # Recommendation
            rec = ""
            if status == "OVERDUE":
                rec = (f"Schedule {stype} immediately — "
                       f"{days_since} days since last service")
            elif status == "DUE SOON":
                rec = (f"Book {stype} within {days_until} days — "
                       f"due {predicted_date}")
            elif status == "UPCOMING":
                rec = f"Plan {stype} around {predicted_date}"
            else:
                rec = f"Next {stype} expected around {predicted_date or 'unknown'}"

            predictions.append({
                "service_type":       stype,
                "count":              count,
                "last_date":          last_date.strftime("%d-%m-%Y"),
                "days_since_str":     f"{days_since} days",
                "avg_interval_str":   (f"{int(avg_interval)} days"
                                       if avg_interval else "—"),
                "expected_cost_str":  (f"Rs.{avg_cost:,.0f}"
                                       if avg_cost > 0 else "—"),
                "predicted_date":     predicted_date,
                "status":             status,
                "recommendation":     rec,
            })

        # Also check fleet-wide common services not yet done for this bus
        fleet_common = db_read("""
            SELECT service_type, COUNT(DISTINCT v_no) as bus_count,
                   AVG(CAST(amount AS REAL)) as avg_cost
            FROM maintenance
            WHERE v_no != ?
            GROUP BY service_type
            HAVING bus_count >= 2
            ORDER BY bus_count DESC LIMIT 5""", (vno,))

        done_types = {p["service_type"] for p in predictions}
        for fc in fleet_common:
            if fc[0] not in done_types:
                predictions.append({
                    "service_type":      fc[0],
                    "count":             0,
                    "last_date":         "Never done",
                    "days_since_str":    "—",
                    "avg_interval_str":  "Fleet pattern",
                    "expected_cost_str": (f"Rs.{fc[2]:,.0f}"
                                          if fc[2] else "—"),
                    "predicted_date":    None,
                    "status":            "UPCOMING",
                    "recommendation":    (f"Common service in fleet "
                                          f"({fc[1]} other buses) — "
                                          "consider scheduling"),
                })

        return predictions


    # ══════════════════════════════════════════════════
    #  FULL SYSTEM INTELLIGENCE REPORT
    # ══════════════════════════════════════════════════
    def _compile_full_report(self):
        today = datetime.today()
        r = {}
        r["total_buses"]    = db_read("SELECT COUNT(*) FROM bus_history")[0][0]
        r["total_services"] = db_read("SELECT COUNT(*) FROM maintenance")[0][0]
        r["total_trips"]    = db_read("SELECT COUNT(*) FROM bus_running")[0][0]
        r["total_cost"]     = db_read("SELECT SUM(CAST(amount AS REAL)) FROM maintenance")[0][0] or 0

        issues = []
        alerts = check_alerts()
        expired = [a for a in alerts if a["level"] == "danger"]
        warning = [a for a in alerts if a["level"] == "warning"]
        if expired:
            issues.append({"rank":1,"issue":f"{len(expired)} document(s) EXPIRED",
                "detail":", ".join(set(a["bus"] for a in expired[:5])),"severity":"CRITICAL"})
        if warning:
            issues.append({"rank":2,"issue":f"{len(warning)} document(s) expiring soon",
                "detail":", ".join(set(a["bus"] for a in warning[:5])),"severity":"HIGH"})
        overdue = []
        for b in db_read("SELECT v_no FROM bus_history"):
            last = db_read("SELECT date FROM maintenance WHERE v_no=? ORDER BY date DESC LIMIT 1",(b[0],))
            if not last:
                overdue.append(b[0]); continue
            for fmt in ("%d-%m-%Y","%d/%m/%Y","%Y-%m-%d"):
                try:
                    if (today - datetime.strptime(last[0][0], fmt)).days > 90:
                        overdue.append(b[0])
                    break
                except ValueError: pass
        if overdue:
            issues.append({"rank":3,"issue":f"{len(overdue)} bus(es) overdue for service",
                "detail":", ".join(overdue[:5]),"severity":"HIGH"})
        poor_mil = db_read("""SELECT v_no, AVG(CAST(mileage AS REAL)) as avg FROM bus_running
            WHERE mileage IS NOT NULL AND mileage != ''
            GROUP BY v_no HAVING avg < 6.0 ORDER BY avg ASC LIMIT 3""")
        if poor_mil:
            issues.append({"rank":4,"issue":f"{len(poor_mil)} bus(es) with poor mileage",
                "detail":", ".join(f"{x[0]} ({x[1]:.1f} km/L)" for x in poor_mil),"severity":"MEDIUM"})
        repeat = db_read("""SELECT v_no, service_type, COUNT(*) as cnt FROM maintenance
            GROUP BY v_no, service_type HAVING cnt >= 4 ORDER BY cnt DESC LIMIT 3""")
        if repeat:
            issues.append({"rank":5,"issue":f"{len(repeat)} recurring repair pattern(s)",
                "detail":", ".join(f"{x[0]}: {x[1]} x{x[2]}" for x in repeat),"severity":"MEDIUM"})
        while len(issues) < 5:
            issues.append({"rank":len(issues)+1,"issue":"No further issues detected",
                "detail":"Fleet is in good condition","severity":"LOW"})
        r["top_issues"] = issues[:5]

        high_risk, best = [], []
        for b in db_read("SELECT v_no FROM bus_history"):
            row = db_read("SELECT v_no,make,seating,steering,year_p,chasis,engine,"
                "permit_valid,insurance_valid,bus_value,ins_cover,fc_valid "
                "FROM bus_history WHERE v_no=?", (b[0],))
            if not row: continue
            sd = self._calculate_health(row[0])
            if sd["score"] < 50: high_risk.append(sd)
            elif sd["score"] >= 70: best.append(sd)
        high_risk.sort(key=lambda x: x["score"])
        best.sort(key=lambda x: -x["score"])
        r["high_risk"] = high_risk[:5]
        r["best"]      = best[:5]

        fleet_avg = r["total_cost"] / max(r["total_buses"], 1)
        cost_opts = []
        for tc in db_read("SELECT v_no, SUM(CAST(amount AS REAL)) as t FROM maintenance GROUP BY v_no ORDER BY t DESC LIMIT 3"):
            if tc[1] and tc[1] > fleet_avg * 1.5:
                cost_opts.append(f"Bus {tc[0]}: Rs.{tc[1]:,.0f} — {tc[1]/fleet_avg:.1f}x fleet avg")
        for v in db_read("SELECT vendor, AVG(CAST(amount AS REAL)) as avg, COUNT(*) as cnt FROM maintenance WHERE vendor IS NOT NULL AND vendor != '' GROUP BY vendor ORDER BY avg DESC LIMIT 2"):
            if v[1] and v[1] > 10000:
                cost_opts.append(f"Vendor '{v[0]}': avg Rs.{v[1]:,.0f}/job ({v[2]} jobs) — negotiate")
        fc = db_read("SELECT SUM(CAST(amount AS REAL)) FROM maintenance WHERE LOWER(service_type) LIKE '%filter%'")[0][0] or 0
        if fc > 5000: cost_opts.append(f"Bulk purchase filters — Rs.{fc:,.0f} spent, save 15-20%")
        tc2 = db_read("SELECT SUM(CAST(amount AS REAL)) FROM maintenance WHERE LOWER(service_type) LIKE '%tyre%'")[0][0] or 0
        if tc2 > 10000: cost_opts.append(f"Monthly tyre checks — save Rs.{tc2*0.2:,.0f}/year")
        if not cost_opts: cost_opts.append("Costs within normal range")
        r["cost_opts"] = cost_opts[:5]

        actions = []
        if expired: actions.append({"priority":"URGENT","action":f"Renew expired documents for {len(expired)} bus(es)","deadline":"This week"})
        if overdue: actions.append({"priority":"HIGH","action":f"Schedule service for {len(overdue)} overdue bus(es)","deadline":"Within 2 weeks"})
        if high_risk: actions.append({"priority":"HIGH","action":f"Full inspection for {len(high_risk)} high-risk bus(es)","deadline":"This month"})
        if poor_mil: actions.append({"priority":"MEDIUM","action":f"Engine/filter service for {len(poor_mil)} low-mileage bus(es)","deadline":"Within 1 month"})
        actions.append({"priority":"ONGOING","action":"Maintain 3-month preventive service schedule","deadline":"Continuous"})
        r["actions"] = actions[:6]
        r["generated"]    = today.strftime("%d %B %Y  %H:%M")
        r["generated_by"] = self.username
        return r

    def _show_full_report(self):
        data = self._compile_full_report()
        win = tk.Toplevel(self.root)
        win.title("Full System Intelligence Report")
        win.geometry("900x700")
        win.configure(bg=C["root"])
        win.grab_set()
        try: win.state("zoomed")
        except Exception: pass

        tk.Frame(win, bg=C["purple"], height=4).pack(fill="x")
        hdr = tk.Frame(win, bg=C["topbar"])
        hdr.pack(fill="x")
        tk.Label(hdr, text="🧠  Full System Intelligence Report",
                 bg=C["topbar"], fg=C["text"],
                 font=("Segoe UI",13,"bold")).pack(side="left", padx=20, pady=12)
        tk.Label(hdr, text=f"Generated: {data['generated']}  |  By: {data['generated_by']}",
                 bg=C["topbar"], fg=C["text3"], font=F["micro"]).pack(side="right", padx=20)

        canvas = tk.Canvas(win, bg=C["root"], highlightthickness=0)
        sb = ttk.Scrollbar(win, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=C["root"])
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0,0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>",
            lambda ev: canvas.yview_scroll(int(-1*(ev.delta/120)), "units")))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        kpi_f = tk.Frame(inner, bg=C["root"])
        kpi_f.pack(fill="x", padx=12, pady=(10,6))
        for label, val, color in [
            ("Total Buses",    data["total_buses"],    C["purple"]),
            ("Total Services", data["total_services"], C["blue"]),
            ("Total Trips",    data["total_trips"],    C["amber"]),
            ("Total Cost",     f"Rs.{data['total_cost']:,.0f}", C["green"]),
        ]:
            box = tk.Frame(kpi_f, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
            box.pack(side="left", expand=True, fill="x", padx=(0,8))
            tk.Frame(box, bg=color, height=3).pack(fill="x")
            tk.Label(box, text=str(val), bg=C["card"], fg=color,
                     font=("Segoe UI",18,"bold")).pack(pady=(8,0))
            tk.Label(box, text=label, bg=C["card"], fg=C["text3"], font=F["label"]).pack(pady=(0,8))

        def section(title, color, icon):
            f = tk.Frame(inner, bg=C["card"], highlightthickness=1, highlightbackground=color)
            f.pack(fill="x", padx=12, pady=4)
            hf = tk.Frame(f, bg=color); hf.pack(fill="x")
            tk.Label(hf, text=f"  {icon}  {title}", bg=color, fg="white",
                     font=("Segoe UI",9,"bold")).pack(side="left", padx=8, pady=7)
            bf = tk.Frame(f, bg=C["card"]); bf.pack(fill="x", padx=14, pady=8)
            return bf

        sev_col = {"CRITICAL":C["rose"],"HIGH":C["amber"],"MEDIUM":C["blue"],
                   "LOW":C["green"],"URGENT":C["rose"],"ONGOING":C["text3"]}

        b1 = section("TOP 5 ISSUES", C["rose"], "⚠")
        for iss in data["top_issues"]:
            col = sev_col.get(iss["severity"], C["text2"])
            r2 = tk.Frame(b1, bg=C["card"]); r2.pack(fill="x", pady=2)
            tk.Label(r2, text=f"  {iss['rank']}.", bg=C["card"], fg=col,
                     font=("Segoe UI",9,"bold"), width=4).pack(side="left")
            tk.Label(r2, text=f"[{iss['severity']}]  {iss['issue']}", bg=C["card"], fg=col,
                     font=("Segoe UI",9,"bold")).pack(side="left")
            tk.Label(r2, text=f"  {iss['detail']}", bg=C["card"], fg=C["text3"],
                     font=F["small"]).pack(side="left")

        b2 = section("COST OPTIMIZATION IDEAS", C["purple"], "💰")
        for i, opt in enumerate(data["cost_opts"], 1):
            r2 = tk.Frame(b2, bg=C["card"]); r2.pack(fill="x", pady=2)
            tk.Label(r2, text=f"  {i}.", bg=C["card"], fg=C["purple"],
                     font=("Segoe UI",9,"bold"), width=4).pack(side="left")
            tk.Label(r2, text=opt, bg=C["card"], fg=C["text"],
                     font=F["small"], wraplength=750, justify="left").pack(side="left")

        b3 = section("HIGH-RISK VEHICLES", C["rose"], "🚨")
        if data["high_risk"]:
            for sd in data["high_risk"]:
                r2 = tk.Frame(b3, bg="#fff5f5", highlightthickness=1, highlightbackground=C["rose"])
                r2.pack(fill="x", pady=2)
                tk.Label(r2, text=f"  🚌 {sd['vno']}  ({sd['make']}  {sd['year']})",
                         bg="#fff5f5", fg=C["rose"], font=("Segoe UI",9,"bold")).pack(side="left", padx=8, pady=4)
                tk.Label(r2, text=f"Score: {sd['score']}/100  ({sd['status']})",
                         bg="#fff5f5", fg=C["rose"], font=F["small"]).pack(side="right", padx=8)
        else:
            tk.Label(b3, text="No high-risk vehicles detected.", bg=C["card"],
                     fg=C["green"], font=F["small"]).pack(anchor="w")

        b4 = section("BEST PERFORMING VEHICLES", C["green"], "⭐")
        if data["best"]:
            for sd in data["best"]:
                r2 = tk.Frame(b4, bg="#f0fdf4", highlightthickness=1, highlightbackground=C["green"])
                r2.pack(fill="x", pady=2)
                tk.Label(r2, text=f"  🚌 {sd['vno']}  ({sd['make']}  {sd['year']})",
                         bg="#f0fdf4", fg=C["green"], font=("Segoe UI",9,"bold")).pack(side="left", padx=8, pady=4)
                tk.Label(r2, text=f"Score: {sd['score']}/100  ({sd['status']})",
                         bg="#f0fdf4", fg=C["green"], font=F["small"]).pack(side="right", padx=8)
        else:
            tk.Label(b4, text="No buses with high health scores yet.", bg=C["card"],
                     fg=C["text3"], font=F["small"]).pack(anchor="w")

        b5 = section("ACTION PLAN", C["amber"], "📌")
        for i, act in enumerate(data["actions"], 1):
            col = sev_col.get(act["priority"], C["text2"])
            r2 = tk.Frame(b5, bg=C["card"]); r2.pack(fill="x", pady=2)
            tk.Label(r2, text=f"  {i}.", bg=C["card"], fg=col,
                     font=("Segoe UI",9,"bold"), width=4).pack(side="left")
            tk.Label(r2, text=f"[{act['priority']}]", bg=col, fg="white",
                     font=("Segoe UI",7,"bold")).pack(side="left")
            tk.Label(r2, text=f"  {act['action']}", bg=C["card"], fg=C["text"],
                     font=F["small"]).pack(side="left")
            tk.Label(r2, text=f"  {act['deadline']}", bg=C["card"], fg=C["text3"],
                     font=F["micro"]).pack(side="right", padx=8)

        bf2 = tk.Frame(inner, bg=C["root"])
        bf2.pack(fill="x", padx=12, pady=(8,12))
        Btn(bf2, "⬇  Download PDF", lambda: self._full_report_pdf(data), bg=C["purple"]).pack(side="left", padx=(0,8))
        Btn(bf2, "✕  Close", win.destroy, bg=C["rose"]).pack(side="right")

    def _full_report_pdf(self, data):
        fname = f"FullReport_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        fpath = os.path.join(os.getcwd(), fname)
        from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                         Table, TableStyle, HRFlowable)
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors as RC
        from reportlab.lib.units import cm
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
        doc = SimpleDocTemplate(fpath, pagesize=A4,
                                rightMargin=2*cm, leftMargin=2*cm,
                                topMargin=2*cm, bottomMargin=2*cm)
        W = 17*cm; story = []
        def ps(n,sz,bold=False,col="#1e293b",align=TA_LEFT,sa=6):
            return ParagraphStyle(n,fontSize=sz,
                fontName="Helvetica-Bold" if bold else "Helvetica",
                textColor=RC.HexColor(col),alignment=align,spaceAfter=sa,leading=sz*1.4)
        story += [Paragraph("AKDDR TRUST", ps("t",20,True,"#7c3aed",TA_CENTER,2)),
                  Paragraph("Full System Intelligence Report", ps("s",11,False,"#64748b",TA_CENTER,4)),
                  HRFlowable(width=W,thickness=2,color=RC.HexColor("#7c3aed")),
                  Spacer(1,0.2*cm),
                  Paragraph(f"Generated: {data['generated']}  |  By: {data['generated_by']}",
                             ps("g",9,False,"#64748b",TA_CENTER,12))]
        kpi = Table([["Total Buses",str(data["total_buses"]),"Total Services",str(data["total_services"]),
                      "Total Trips",str(data["total_trips"]),"Total Cost",f"Rs.{data['total_cost']:,.0f}"]],
                    colWidths=[2.5*cm]*8)
        kpi.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),RC.HexColor("#f5f3ff")),
            ("FONTNAME",(0,0),(-1,-1),"Helvetica-Bold"),("FONTSIZE",(0,0),(-1,-1),9),
            ("ALIGN",(0,0),(-1,-1),"CENTER"),("GRID",(0,0),(-1,-1),0.3,RC.HexColor("#e2e8f0")),
            ("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6)]))
        story += [kpi, Spacer(1,0.3*cm)]
        sev_hex = {"CRITICAL":"#f43f5e","HIGH":"#f59e0b","MEDIUM":"#3b82f6",
                   "LOW":"#10b981","URGENT":"#f43f5e","ONGOING":"#64748b"}
        def sec_hdr(title, col):
            t = Table([[Paragraph(f"  {title}",ps("sh",10,True,"#ffffff",TA_LEFT,0))]],colWidths=[W])
            t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),RC.HexColor(col)),
                ("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7),
                ("LEFTPADDING",(0,0),(-1,-1),8)]))
            return t
        story += [sec_hdr("TOP 5 ISSUES","#f43f5e"),Spacer(1,0.1*cm)]
        for iss in data["top_issues"]:
            col = sev_hex.get(iss["severity"],"#64748b")
            story.append(Paragraph(
                f"  {iss['rank']}. [{iss['severity']}]  {iss['issue']}  —  {iss['detail']}",
                ps("i",9,False,col,TA_LEFT,3)))
        story.append(Spacer(1,0.3*cm))
        story += [sec_hdr("COST OPTIMIZATION IDEAS","#7c3aed"),Spacer(1,0.1*cm)]
        for i,opt in enumerate(data["cost_opts"],1):
            story.append(Paragraph(f"  {i}. {opt}",ps("c",9,False,"#1e293b",TA_LEFT,3)))
        story.append(Spacer(1,0.3*cm))
        story += [sec_hdr("HIGH-RISK VEHICLES","#f43f5e"),Spacer(1,0.1*cm)]
        if data["high_risk"]:
            hd = [["Bus","Make","Year","Score","Status"]]
            for sd in data["high_risk"]:
                hd.append([sd["vno"],sd["make"],sd["year"],str(sd["score"]),sd["status"]])
            ht = Table(hd,colWidths=[3*cm,4*cm,2.5*cm,2.5*cm,5*cm])
            ht.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),RC.HexColor("#fff5f5")),
                ("TEXTCOLOR",(0,0),(-1,0),RC.HexColor("#f43f5e")),
                ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),
                ("FONTSIZE",(0,0),(-1,-1),9),("ALIGN",(0,0),(-1,-1),"CENTER"),
                ("GRID",(0,0),(-1,-1),0.3,RC.HexColor("#e2e8f0")),
                ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5)]))
            story.append(ht)
        else:
            story.append(Paragraph("  No high-risk vehicles.",ps("nr",9,False,"#10b981",TA_LEFT,3)))
        story.append(Spacer(1,0.3*cm))
        story += [sec_hdr("BEST PERFORMING VEHICLES","#10b981"),Spacer(1,0.1*cm)]
        if data["best"]:
            bd = [["Bus","Make","Year","Score","Status"]]
            for sd in data["best"]:
                bd.append([sd["vno"],sd["make"],sd["year"],str(sd["score"]),sd["status"]])
            bt2 = Table(bd,colWidths=[3*cm,4*cm,2.5*cm,2.5*cm,5*cm])
            bt2.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),RC.HexColor("#f0fdf4")),
                ("TEXTCOLOR",(0,0),(-1,0),RC.HexColor("#10b981")),
                ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),
                ("FONTSIZE",(0,0),(-1,-1),9),("ALIGN",(0,0),(-1,-1),"CENTER"),
                ("GRID",(0,0),(-1,-1),0.3,RC.HexColor("#e2e8f0")),
                ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5)]))
            story.append(bt2)
        story.append(Spacer(1,0.3*cm))
        story += [sec_hdr("ACTION PLAN","#f59e0b"),Spacer(1,0.1*cm)]
        for i,act in enumerate(data["actions"],1):
            col = sev_hex.get(act["priority"],"#64748b")
            story.append(Paragraph(
                f"  {i}. [{act['priority']}]  {act['action']}  —  Deadline: {act['deadline']}",
                ps("a",9,False,col,TA_LEFT,3)))
        story.append(Spacer(1,0.5*cm))
        story.append(HRFlowable(width=W,thickness=1,color=RC.HexColor("#e2e8f0")))
        story.append(Spacer(1,0.2*cm))
        story.append(Paragraph(
            f"AKDDR TRUST Transport Management System  |  "
            f"Full Intelligence Report  |  {data['generated']}  |  Confidential",
            ps("ft",7,False,"#94a3b8",TA_CENTER,0)))
        doc.build(story)
        try:
            if sys.platform == "win32": os.startfile(fpath)
            elif sys.platform == "darwin": subprocess.call(["open",fpath])
            else: subprocess.call(["xdg-open",fpath])
        except Exception: pass
        messagebox.showinfo("Report Saved", f"PDF saved:\n{fpath}")

    # ══════════════════════════════════════════════════
    #  PERIOD COMPARISON ANALYSIS
    # ══════════════════════════════════════════════════
    def _get_period_metrics(self, month, year):
        """Fetch all metrics for a given month/year."""
        m = str(month).zfill(2)
        y = str(year)
        return {
            "label":    f"{datetime(year, month, 1).strftime('%B %Y')}",
            "services": db_read("""
                SELECT COUNT(*) FROM maintenance
                WHERE substr(date,4,2)=? AND substr(date,7,4)=?""",
                (m, y))[0][0] or 0,
            "cost":     db_read("""
                SELECT SUM(CAST(amount AS REAL)) FROM maintenance
                WHERE substr(date,4,2)=? AND substr(date,7,4)=?""",
                (m, y))[0][0] or 0,
            "trips":    db_read("""
                SELECT COUNT(*) FROM bus_running
                WHERE substr(date,4,2)=? AND substr(date,7,4)=?""",
                (m, y))[0][0] or 0,
            "diesel":   db_read("""
                SELECT SUM(CAST(diesel AS REAL)) FROM bus_running
                WHERE substr(date,4,2)=? AND substr(date,7,4)=?""",
                (m, y))[0][0] or 0,
            "avg_mileage": db_read("""
                SELECT AVG(CAST(mileage AS REAL)) FROM bus_running
                WHERE substr(date,4,2)=? AND substr(date,7,4)=?
                AND mileage IS NOT NULL AND mileage != ''""",
                (m, y))[0][0] or 0,
            "top_service": (db_read("""
                SELECT service_type, COUNT(*) as cnt FROM maintenance
                WHERE substr(date,4,2)=? AND substr(date,7,4)=?
                GROUP BY service_type ORDER BY cnt DESC LIMIT 1""",
                (m, y)) or [("—", 0)])[0][0],
            "unique_buses_serviced": db_read("""
                SELECT COUNT(DISTINCT v_no) FROM maintenance
                WHERE substr(date,4,2)=? AND substr(date,7,4)=?""",
                (m, y))[0][0] or 0,
        }

    def _show_period_comparison(self):
        """Open comparison popup window."""
        today = datetime.today()
        cur_m, cur_y = today.month, today.year
        if cur_m == 1:
            prev_m, prev_y = 12, cur_y - 1
        else:
            prev_m, prev_y = cur_m - 1, cur_y

        curr = self._get_period_metrics(cur_m, cur_y)
        prev = self._get_period_metrics(prev_m, prev_y)
        insights = self._compare_periods(curr, prev)

        # ── Popup window ─────────────────────────────
        win = tk.Toplevel(self.root)
        win.title("Period Comparison")
        win.geometry("860x680")
        win.configure(bg=C["root"])
        win.grab_set()

        # Header
        tk.Frame(win, bg=C["purple"], height=4).pack(fill="x")
        hdr = tk.Frame(win, bg=C["topbar"])
        hdr.pack(fill="x")
        tk.Label(hdr, text="📊  Period Comparison Analysis",
                 bg=C["topbar"], fg=C["text"],
                 font=("Segoe UI", 12, "bold")).pack(side="left", padx=20, pady=12)
        tk.Label(hdr,
                 text=f"{prev['label']}  vs  {curr['label']}",
                 bg=C["topbar"], fg=C["purple"],
                 font=F["body"]).pack(side="right", padx=20)

        # Scrollable body
        canvas = tk.Canvas(win, bg=C["root"], highlightthickness=0)
        sb = ttk.Scrollbar(win, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=C["root"])
        inner.bind("<Configure>",
                   lambda e: canvas.configure(
                       scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True, padx=0)
        sb.pack(side="right", fill="y")

        def _scroll(e):
            canvas.yview_scroll(int(-1*(e.delta/120)), "units")
        canvas.bind("<Enter>",
                    lambda e: canvas.bind_all("<MouseWheel>", _scroll))
        canvas.bind("<Leave>",
                    lambda e: canvas.unbind_all("<MouseWheel>"))

        # ── Metrics comparison table ─────────────────
        metrics_card = tk.Frame(inner, bg=C["card"],
                                highlightthickness=1,
                                highlightbackground=C["border"])
        metrics_card.pack(fill="x", padx=12, pady=(10, 6))
        hdr2 = tk.Frame(metrics_card, bg=C["purple"])
        hdr2.pack(fill="x")
        for col_text, col_width in [
            ("Metric", 200), (prev["label"], 180),
            (curr["label"], 180), ("Change", 160)
        ]:
            tk.Label(hdr2, text=col_text, bg=C["purple"], fg="white",
                     font=F["label"], width=col_width//8,
                     anchor="center").pack(side="left", padx=8, pady=8)

        metrics_rows = [
            ("Services",         prev["services"],      curr["services"],      ""),
            ("Maintenance Cost", prev["cost"],           curr["cost"],          "Rs."),
            ("Trips",            prev["trips"],          curr["trips"],         ""),
            ("Diesel Used (L)",  prev["diesel"],         curr["diesel"],        ""),
            ("Avg Mileage",      prev["avg_mileage"],    curr["avg_mileage"],   "km/L"),
            ("Buses Serviced",   prev["unique_buses_serviced"],
                                 curr["unique_buses_serviced"],                 ""),
            ("Top Service",      prev["top_service"],    curr["top_service"],   ""),
        ]

        for n, (metric, pval, cval, unit) in enumerate(metrics_rows):
            bg = C["row_a"] if n % 2 == 0 else C["row_b"]
            r = tk.Frame(metrics_card, bg=bg)
            r.pack(fill="x")

            tk.Label(r, text=f"  {metric}", bg=bg, fg=C["text"],
                     font=F["small"], width=25, anchor="w").pack(side="left", pady=6)

            # Previous value
            pv_str = (f"Rs.{pval:,.0f}" if unit == "Rs."
                      else f"{pval:.2f} {unit}" if isinstance(pval, float) and unit
                      else f"{pval} {unit}".strip())
            tk.Label(r, text=pv_str, bg=bg, fg=C["text2"],
                     font=F["small"], width=18,
                     anchor="center").pack(side="left", pady=6)

            # Current value
            cv_str = (f"Rs.{cval:,.0f}" if unit == "Rs."
                      else f"{cval:.2f} {unit}" if isinstance(cval, float) and unit
                      else f"{cval} {unit}".strip())
            tk.Label(r, text=cv_str, bg=bg, fg=C["text"],
                     font=("Segoe UI", 9, "bold"), width=18,
                     anchor="center").pack(side="left", pady=6)

            # Change indicator
            if isinstance(pval, (int, float)) and isinstance(cval, (int, float)) and pval > 0:
                diff = cval - pval
                pct  = (diff / pval) * 100
                # For cost/diesel — up is bad; for mileage/trips — up is good
                bad_up = metric in ("Maintenance Cost", "Diesel Used (L)")
                if abs(pct) < 2:
                    arrow, col = "≈ No change", C["text3"]
                elif diff > 0:
                    arrow = f"▲ +{pct:.1f}%"
                    col   = C["rose"] if bad_up else C["green"]
                else:
                    arrow = f"▼ {pct:.1f}%"
                    col   = C["green"] if bad_up else C["rose"]
                tk.Label(r, text=arrow, bg=bg, fg=col,
                         font=("Segoe UI", 9, "bold"), width=16,
                         anchor="center").pack(side="left", pady=6)
            else:
                tk.Label(r, text="—", bg=bg, fg=C["text3"],
                         font=F["small"], width=16,
                         anchor="center").pack(side="left", pady=6)

        # ── Insights ─────────────────────────────────
        for ins in insights:
            sev_colors = {
                "positive": (C["green"], "#f0fdf4"),
                "negative": (C["rose"],  "#fff5f5"),
                "neutral":  (C["blue"],  "#eff6ff"),
            }
            col, bg = sev_colors.get(ins["type"], (C["text2"], C["card2"]))

            cf = tk.Frame(inner, bg=bg,
                          highlightthickness=1, highlightbackground=col)
            cf.pack(fill="x", padx=12, pady=4)
            tk.Frame(cf, bg=col, width=5).pack(side="left", fill="y")
            body = tk.Frame(cf, bg=bg)
            body.pack(side="left", fill="both", expand=True, padx=14, pady=10)

            # Insight
            ir = tk.Frame(body, bg=bg)
            ir.pack(fill="x")
            icon = {"positive": "✅", "negative": "⚠", "neutral": "ℹ"}.get(
                ins["type"], "•")
            tk.Label(ir, text=f"{icon}  {ins['insight']}",
                     bg=bg, fg=col,
                     font=("Segoe UI", 10, "bold")).pack(side="left")

            # Cause
            tk.Label(body, text=f"  Cause:   {ins['cause']}",
                     bg=bg, fg=C["text"],
                     font=F["small"]).pack(anchor="w", pady=(4, 0))

            # Action
            tk.Label(body, text=f"  Action:  {ins['action']}",
                     bg=bg, fg=col,
                     font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(2, 0))

        # Close button
        Btn(inner, "✕  Close", win.destroy,
            bg=C["rose"]).pack(pady=12)

    def _compare_periods(self, curr, prev):
        """Generate insights by comparing two period metrics."""
        insights = []

        def pct_change(c, p):
            if p == 0: return None
            return ((c - p) / p) * 100

        # ── Maintenance cost ─────────────────────────
        cost_chg = pct_change(curr["cost"], prev["cost"])
        if cost_chg is not None:
            if cost_chg > 20:
                insights.append({
                    "type":    "negative",
                    "insight": f"Maintenance cost increased by {cost_chg:.1f}% "
                               f"(Rs.{prev['cost']:,.0f} → Rs.{curr['cost']:,.0f})",
                    "cause":   "More services performed, higher-cost repairs, "
                               "or new vendor with higher rates",
                    "action":  "Review service records — identify if increase is "
                               "due to emergency repairs or scheduled maintenance"
                })
            elif cost_chg < -15:
                insights.append({
                    "type":    "positive",
                    "insight": f"Maintenance cost reduced by {abs(cost_chg):.1f}% "
                               f"(Rs.{prev['cost']:,.0f} → Rs.{curr['cost']:,.0f})",
                    "cause":   "Fewer breakdowns, better preventive maintenance, "
                               "or vendor negotiation",
                    "action":  "Continue current maintenance practices — "
                               "document what worked for future reference"
                })
            else:
                insights.append({
                    "type":    "neutral",
                    "insight": f"Maintenance cost stable "
                               f"({cost_chg:+.1f}% change)",
                    "cause":   "Consistent service pattern",
                    "action":  "Maintain current schedule"
                })

        # ── Services count ───────────────────────────
        svc_chg = pct_change(curr["services"], prev["services"])
        if svc_chg is not None and abs(svc_chg) > 25:
            if svc_chg > 0:
                insights.append({
                    "type":    "negative",
                    "insight": f"Service count increased by {svc_chg:.1f}% "
                               f"({prev['services']} → {curr['services']} services)",
                    "cause":   "More breakdowns, deferred maintenance catching up, "
                               "or fleet expansion",
                    "action":  "Analyse which buses drove the increase — "
                               "implement preventive schedule"
                })
            else:
                insights.append({
                    "type":    "positive",
                    "insight": f"Fewer services this period "
                               f"({prev['services']} → {curr['services']})",
                    "cause":   "Preventive maintenance working, "
                               "or buses in good condition",
                    "action":  "Keep up preventive maintenance schedule"
                })

        # ── Mileage ──────────────────────────────────
        mil_chg = pct_change(curr["avg_mileage"], prev["avg_mileage"])
        if mil_chg is not None and prev["avg_mileage"] > 0:
            if mil_chg < -10:
                insights.append({
                    "type":    "negative",
                    "insight": f"Fleet mileage dropped {abs(mil_chg):.1f}% "
                               f"({prev['avg_mileage']:.1f} → "
                               f"{curr['avg_mileage']:.1f} km/L)",
                    "cause":   "Engine wear, clogged filters, tyre pressure issues, "
                               "or overloading",
                    "action":  "Service air filter and fuel system on low-mileage buses"
                })
            elif mil_chg > 10:
                insights.append({
                    "type":    "positive",
                    "insight": f"Fuel efficiency improved by {mil_chg:.1f}% "
                               f"({prev['avg_mileage']:.1f} → "
                               f"{curr['avg_mileage']:.1f} km/L)",
                    "cause":   "Recent engine service, better driving habits, "
                               "or lighter loads",
                    "action":  "Identify which buses improved and replicate practices"
                })

        # ── Trips ────────────────────────────────────
        trip_chg = pct_change(curr["trips"], prev["trips"])
        if trip_chg is not None and abs(trip_chg) > 20:
            if trip_chg > 0:
                insights.append({
                    "type":    "positive",
                    "insight": f"Trip count increased {trip_chg:.1f}% "
                               f"({prev['trips']} → {curr['trips']} trips)",
                    "cause":   "Higher operational demand or more buses active",
                    "action":  "Ensure maintenance keeps pace with increased usage"
                })
            else:
                insights.append({
                    "type":    "negative",
                    "insight": f"Trip count dropped {abs(trip_chg):.1f}% "
                               f"({prev['trips']} → {curr['trips']} trips)",
                    "cause":   "Buses under repair, reduced demand, "
                               "or incomplete log entries",
                    "action":  "Verify all trips are being logged in Running Logs"
                })

        # ── Diesel ───────────────────────────────────
        diesel_chg = pct_change(curr["diesel"], prev["diesel"])
        if diesel_chg is not None and abs(diesel_chg) > 15:
            if diesel_chg > 0 and (trip_chg is None or diesel_chg > trip_chg + 10):
                insights.append({
                    "type":    "negative",
                    "insight": f"Diesel consumption up {diesel_chg:.1f}% "
                               f"disproportionate to trip increase",
                    "cause":   "Engine inefficiency, fuel leaks, "
                               "or overloading",
                    "action":  "Check fuel system and tyre pressure on high-consumption buses"
                })

        # ── No data ──────────────────────────────────
        if not insights:
            insights.append({
                "type":    "neutral",
                "insight": "Insufficient data for meaningful comparison",
                "cause":   "One or both periods have no recorded data",
                "action":  "Ensure maintenance and trip logs are entered regularly"
            })

        return insights

    # ══════════════════════════════════════════════════
    #  COST REDUCTION ANALYSIS
    # ══════════════════════════════════════════════════
    def _run_cost_reduction(self):
        for w in self._ana_inner.winfo_children(): w.destroy()
        for w in self._ana_summary.winfo_children(): w.destroy()

        data = self._analyze_cost_reduction()

        if not data["has_data"]:
            tk.Label(self._ana_inner,
                     text="No maintenance data found. Add records first.",
                     bg=C["root"], fg=C["text3"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return

        self._ana_info.config(
            text=f"Cost analysis — {datetime.now().strftime('%d %b %Y  %H:%M:%S')}")

        # ── Savings potential banner ─────────────────
        banner = tk.Frame(self._ana_inner, bg=C["purple"])
        banner.pack(fill="x", padx=8, pady=(8, 6))
        tk.Label(banner,
                 text=f"  📉  Estimated Savings Potential:  "
                      f"Rs. {data['savings_potential']:,.0f} / year",
                 bg=C["purple"], fg="white",
                 font=("Segoe UI", 12, "bold")).pack(side="left", padx=16, pady=10)
        tk.Label(banner,
                 text=f"  Total Spent: Rs. {data['total_cost']:,.0f}  ",
                 bg=C["purple"], fg="#e0d4ff",
                 font=F["body"]).pack(side="right", padx=16)

        def section(title, color, icon):
            f = tk.Frame(self._ana_inner, bg=C["card"],
                         highlightthickness=1, highlightbackground=color)
            f.pack(fill="x", padx=8, pady=5)
            hdr = tk.Frame(f, bg=color)
            hdr.pack(fill="x")
            tk.Label(hdr, text=f"  {icon}  {title}",
                     bg=color, fg="white",
                     font=("Segoe UI", 9, "bold")).pack(side="left", padx=8, pady=7)
            body = tk.Frame(f, bg=C["card"])
            body.pack(fill="x", padx=16, pady=10)
            return body

        def row(parent, label, value, val_color=None, bold=False):
            r = tk.Frame(parent, bg=C["card"])
            r.pack(fill="x", pady=2)
            tk.Label(r, text=f"  {label}", bg=C["card"],
                     fg=C["text3"], font=F["small"],
                     width=30, anchor="w").pack(side="left")
            tk.Label(r, text=value, bg=C["card"],
                     fg=val_color or C["text"],
                     font=("Segoe UI", 9, "bold") if bold else F["small"]
                     ).pack(side="left")

        def bullet(parent, text, color=None, indent=0):
            r = tk.Frame(parent, bg=C["card"])
            r.pack(fill="x", pady=1)
            tk.Label(r, text=" " * indent + "  →", bg=C["card"],
                     fg=color or C["text3"], font=F["small"]).pack(side="left")
            tk.Label(r, text=f"  {text}", bg=C["card"],
                     fg=C["text"], font=F["small"],
                     wraplength=720, justify="left").pack(side="left")

        # ── 1. High Maintenance Buses ────────────────
        b1 = section("HIGH MAINTENANCE BUSES", C["rose"], "🚌")
        if data["high_cost_buses"]:
            for bus in data["high_cost_buses"]:
                row(b1, f"Bus {bus['v_no']} ({bus['make']})",
                    f"Rs. {bus['total']:,.0f}  ({bus['count']} services)",
                    C["rose"], bold=True)
                for tip in bus["tips"]:
                    bullet(b1, tip, C["rose"], indent=4)
        else:
            bullet(b1, "No buses with unusually high maintenance costs.")

        # ── 2. Vendor Analysis ───────────────────────
        b2 = section("VENDOR COST PATTERNS", C["amber"], "🏪")
        if data["vendor_insights"]:
            for v in data["vendor_insights"]:
                row(b2, f"Vendor: {v['vendor']}",
                    f"Rs. {v['total']:,.0f}  ({v['jobs']} jobs, avg Rs. {v['avg']:,.0f})",
                    C["amber"], bold=True)
                for tip in v["tips"]:
                    bullet(b2, tip, C["amber"], indent=4)
        else:
            bullet(b2, "Not enough vendor data for comparison.")

        # ── 3. Replace vs Repair ─────────────────────
        b3 = section("REPLACE vs REPAIR DECISION", C["rose"], "⚖")
        if data["replace_candidates"]:
            for bus in data["replace_candidates"]:
                row(b3, f"Bus {bus['v_no']} ({bus['make']}, {bus['year']})",
                    f"Total cost Rs. {bus['total']:,.0f}  |  Age: {bus['age']} yrs",
                    C["rose"], bold=True)
                for tip in bus["decision"]:
                    bullet(b3, tip, C["rose"], indent=4)
        else:
            bullet(b3, "No buses currently flagged for replacement consideration.",
                   C["green"])

        # ── 4. Service Type Cost Reduction ───────────
        b4 = section("SERVICE TYPE SAVINGS OPPORTUNITIES", C["blue"], "🔧")
        for item in data["service_savings"]:
            row(b4, item["service"],
                f"Avg Rs. {item['avg']:,.0f}  |  {item['count']} times  |  "
                f"Total Rs. {item['total']:,.0f}",
                C["blue"], bold=True)
            for tip in item["tips"]:
                bullet(b4, tip, C["blue"], indent=4)

        # ── 5. Quick Wins ────────────────────────────
        b5 = section("QUICK WINS — IMMEDIATE ACTIONS", C["green"], "⚡")
        for i, qw in enumerate(data["quick_wins"], 1):
            r2 = tk.Frame(b5, bg=C["card"])
            r2.pack(fill="x", pady=2)
            tk.Label(r2, text=f"  {i}.", bg=C["card"],
                     fg=C["green"], font=("Segoe UI", 9, "bold")).pack(side="left")
            tk.Label(r2, text=f"  {qw['action']}", bg=C["card"],
                     fg=C["text"], font=("Segoe UI", 9, "bold")).pack(side="left")
            tk.Label(r2, text=f"   Save up to Rs. {qw['saving']:,.0f}",
                     bg=C["card"], fg=C["green"],
                     font=F["small"]).pack(side="left")

    def _analyze_cost_reduction(self):
        result = {
            "has_data": False,
            "total_cost": 0,
            "savings_potential": 0,
            "high_cost_buses": [],
            "vendor_insights": [],
            "replace_candidates": [],
            "service_savings": [],
            "quick_wins": [],
        }

        total_row = db_read(
            "SELECT SUM(CAST(amount AS REAL)), COUNT(*) FROM maintenance")[0]
        total_cost = total_row[0] or 0
        total_svc  = total_row[1] or 0
        if total_svc == 0:
            return result
        result["has_data"]   = True
        result["total_cost"] = total_cost
        fleet_avg_per_bus = total_cost / max(
            db_read("SELECT COUNT(*) FROM bus_history")[0][0], 1)

        savings = 0

        # ── 1. High maintenance buses ────────────────
        bus_costs = db_read("""
            SELECT b.v_no, b.make, b.year_p,
                   SUM(CAST(m.amount AS REAL)) as total,
                   COUNT(*) as cnt
            FROM bus_history b
            LEFT JOIN maintenance m ON b.v_no = m.v_no
            GROUP BY b.v_no
            HAVING total > 0
            ORDER BY total DESC""")

        threshold = fleet_avg_per_bus * 1.5
        for bus in bus_costs:
            vno, make, year, total, count = bus
            total = total or 0
            if total > threshold:
                tips = []
                excess = total - fleet_avg_per_bus
                savings += excess * 0.3
                tips.append(
                    f"Spending Rs.{excess:,.0f} above fleet average — "
                    "review service necessity")
                if count > 8:
                    tips.append(
                        f"High frequency ({count} services) — "
                        "consider preventive maintenance schedule")
                tips.append(
                    "Negotiate bulk service rate with regular vendor")
                result["high_cost_buses"].append({
                    "v_no": vno, "make": make or "—",
                    "total": total, "count": count, "tips": tips
                })

        # ── 2. Vendor analysis ───────────────────────
        vendors = db_read("""
            SELECT vendor,
                   COUNT(*) as jobs,
                   SUM(CAST(amount AS REAL)) as total,
                   AVG(CAST(amount AS REAL)) as avg,
                   MAX(CAST(amount AS REAL)) as max_amt
            FROM maintenance
            WHERE vendor IS NOT NULL AND vendor != ''
            GROUP BY vendor
            HAVING jobs >= 2
            ORDER BY total DESC LIMIT 8""")

        if len(vendors) >= 2:
            avg_vendor_rate = sum(v[3] for v in vendors) / len(vendors)
            for v in vendors:
                vendor, jobs, total, avg, max_amt = v
                total = total or 0
                avg   = avg   or 0
                tips  = []
                if avg > avg_vendor_rate * 1.3:
                    excess = (avg - avg_vendor_rate) * jobs
                    savings += excess * 0.5
                    tips.append(
                        f"Charges Rs.{avg-avg_vendor_rate:,.0f} above average — "
                        "compare with other vendors")
                    tips.append(
                        f"Potential saving: Rs.{excess:,.0f} by switching vendor")
                else:
                    tips.append("Rates are competitive — maintain relationship")
                if jobs >= 5:
                    tips.append(
                        f"Frequent vendor ({jobs} jobs) — "
                        "negotiate annual contract for better rates")
                result["vendor_insights"].append({
                    "vendor": vendor, "jobs": jobs,
                    "total": total, "avg": avg, "tips": tips
                })

        # ── 3. Replace vs Repair ─────────────────────
        today_year = datetime.today().year
        for bus in bus_costs:
            vno, make, year, total, count = bus
            total = total or 0
            if not year: continue
            try:
                age = today_year - int(year)
            except ValueError:
                continue
            decision = []
            should_flag = False

            # Rule: age > 12 AND cost > 80k
            if age >= 12 and total > 80000:
                should_flag = True
                decision.append(
                    f"REPLACE RECOMMENDED — {age} years old, "
                    f"Rs.{total:,.0f} spent on maintenance")
                decision.append(
                    "Maintenance cost likely to increase — "
                    "new bus ROI better within 3 years")
                savings += total * 0.4
            elif age >= 10 and total > 50000:
                should_flag = True
                decision.append(
                    f"EVALUATE — {age} years old, Rs.{total:,.0f} spent")
                decision.append(
                    "Get a full mechanical assessment before next major repair")
                decision.append(
                    "If next repair > Rs.30,000 — consider replacement")
            elif age >= 8 and count > 10:
                should_flag = True
                decision.append(
                    f"MONITOR — {age} years old, {count} services recorded")
                decision.append(
                    "Increase preventive maintenance to reduce breakdown costs")

            if should_flag:
                result["replace_candidates"].append({
                    "v_no": vno, "make": make or "—",
                    "year": year, "age": age,
                    "total": total, "decision": decision
                })

        # ── 4. Service type savings ──────────────────
        svc_costs = db_read("""
            SELECT service_type,
                   COUNT(*) as cnt,
                   SUM(CAST(amount AS REAL)) as total,
                   AVG(CAST(amount AS REAL)) as avg
            FROM maintenance
            GROUP BY service_type
            ORDER BY total DESC LIMIT 6""")

        PREVENTABLE = {
            "TYRE":    "Regular pressure checks reduce tyre wear by 20%",
            "BATTERY": "Monthly terminal cleaning extends battery life by 1-2 years",
            "OIL FILTER, DIESEL FILTER & AIR FILTER CHANGING WORK":
                       "Scheduled filter changes prevent engine damage",
            "WIRING WORK": "Annual wiring inspection prevents costly failures",
            "RADIATOR SERVICE": "Monthly coolant level checks prevent radiator damage",
        }
        for svc in svc_costs:
            stype, cnt, total, avg = svc
            total = total or 0
            avg   = avg   or 0
            tips  = []
            if stype in PREVENTABLE:
                tips.append(f"Preventive tip: {PREVENTABLE[stype]}")
                savings += total * 0.15
            if cnt >= 3:
                tips.append(
                    f"Recurring service ({cnt} times) — "
                    "bulk purchase of parts can reduce cost by 10-15%")
            if avg > 10000:
                tips.append(
                    "High-cost service — always get 2 quotes before approving")
            if tips:
                result["service_savings"].append({
                    "service": stype, "count": cnt,
                    "total": total, "avg": avg, "tips": tips
                })

        # ── 5. Quick wins ────────────────────────────
        qw = []

        # Preventive maintenance
        overdue_count = 0
        for b in db_read("SELECT v_no FROM bus_history"):
            last = db_read("""
                SELECT date FROM maintenance WHERE v_no=?
                ORDER BY date DESC LIMIT 1""", (b[0],))
            if not last:
                overdue_count += 1
                continue
            for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
                try:
                    d = datetime.strptime(last[0][0], fmt)
                    if (datetime.today() - d).days > 90:
                        overdue_count += 1
                    break
                except ValueError:
                    pass
        if overdue_count > 0:
            qw.append({
                "action": f"Schedule preventive service for {overdue_count} overdue buses",
                "saving": overdue_count * 5000
            })

        # Vendor negotiation
        if len(vendors) >= 2:
            qw.append({
                "action": "Negotiate annual maintenance contract with top vendor",
                "saving": total_cost * 0.10
            })

        # Filter bulk purchase
        filter_cost = db_read("""
            SELECT SUM(CAST(amount AS REAL)) FROM maintenance
            WHERE LOWER(service_type) LIKE '%filter%'""")[0][0] or 0
        if filter_cost > 5000:
            qw.append({
                "action": "Buy filters in bulk — reduces per-unit cost by 15-20%",
                "saving": filter_cost * 0.15
            })

        # Tyre management
        tyre_cost = db_read("""
            SELECT SUM(CAST(amount AS REAL)) FROM maintenance
            WHERE LOWER(service_type) LIKE '%tyre%'""")[0][0] or 0
        if tyre_cost > 10000:
            qw.append({
                "action": "Implement monthly tyre pressure checks — extends tyre life",
                "saving": tyre_cost * 0.20
            })

        # Driver training
        poor_mil = db_read("""
            SELECT COUNT(DISTINCT v_no) FROM bus_running
            WHERE CAST(mileage AS REAL) < 6.0
            AND mileage IS NOT NULL AND mileage != ''""")[0][0] or 0
        if poor_mil > 0:
            diesel_cost = db_read("""
                SELECT SUM(CAST(diesel AS REAL)) FROM bus_running""")[0][0] or 0
            qw.append({
                "action": f"Driver fuel-efficiency training for {poor_mil} buses",
                "saving": diesel_cost * 150 * 0.10  # assume Rs.150/L
            })

        result["quick_wins"]        = sorted(qw, key=lambda x: -x["saving"])[:5]
        result["savings_potential"] = round(savings, 0)
        return result

    # ══════════════════════════════════════════════════
    #  BILL VERIFICATION
    # ══════════════════════════════════════════════════
    def _run_bill_check(self):
        for w in self._ana_inner.winfo_children(): w.destroy()
        for w in self._ana_summary.winfo_children(): w.destroy()

        svc = self._bc_svc.get().strip()
        amt_str = self._bc_amt.get().strip()
        vno = self._bc_vno.get().strip()

        if not svc:
            tk.Label(self._ana_inner, text="Please select a Service Type.",
                     bg=C["root"], fg=C["text3"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return
        if not amt_str:
            tk.Label(self._ana_inner, text="Please enter the Amount.",
                     bg=C["root"], fg=C["text3"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return
        try:
            amount = float(amt_str)
        except ValueError:
            tk.Label(self._ana_inner, text="Amount must be a number.",
                     bg=C["root"], fg=C["text3"],
                     font=("Segoe UI", 11)).pack(pady=40)
            return

        result = self._check_bill(svc, amount, vno)
        self._ana_info.config(
            text=f"Bill check: {svc}  —  Rs.{amount:,.0f}")

        # Verdict banner
        v_colors = {
            "NORMAL":     (C["green"], "#f0fdf4"),
            "SUSPICIOUS": (C["amber"], "#fffbeb"),
            "OVERPRICED": (C["rose"],  "#fff5f5"),
        }
        v_col, v_bg = v_colors.get(result["verdict"], (C["blue"], "#eff6ff"))

        banner = tk.Frame(self._ana_inner, bg=v_col)
        banner.pack(fill="x", padx=8, pady=(8, 6))
        icon = {"NORMAL": "✅", "SUSPICIOUS": "⚠", "OVERPRICED": "🚨"}.get(
            result["verdict"], "ℹ")
        tk.Label(banner,
                 text=f"  {icon}  VERDICT: {result['verdict']}",
                 bg=v_col, fg="white",
                 font=("Segoe UI", 14, "bold")).pack(side="left", padx=16, pady=12)
        tk.Label(banner,
                 text=f"Rs. {amount:,.0f}  ",
                 bg=v_col, fg="white",
                 font=("Segoe UI", 12, "bold")).pack(side="right", padx=16)

        def sec(title, color):
            f = tk.Frame(self._ana_inner, bg=C["card"],
                         highlightthickness=1, highlightbackground=color)
            f.pack(fill="x", padx=8, pady=4)
            hdr = tk.Frame(f, bg=color)
            hdr.pack(fill="x")
            tk.Label(hdr, text=f"  {title}", bg=color, fg="white",
                     font=("Segoe UI", 9, "bold")).pack(side="left", padx=8, pady=7)
            body = tk.Frame(f, bg=C["card"])
            body.pack(fill="x", padx=16, pady=10)
            return body

        # Stats from DB
        b1 = sec("📊  COMPARISON WITH PAST RECORDS", C["blue"])
        stats = result["stats"]
        rows_data = [
            ("Service Type",        svc,                          C["blue"]),
            ("Amount Entered",      f"Rs. {amount:,.0f}",         v_col),
            ("Past Records Found",  str(stats["count"]),          C["text2"]),
            ("Past Average Cost",   f"Rs. {stats['avg']:,.0f}"
                                    if stats["avg"] else "No data", C["text2"]),
            ("Past Minimum",        f"Rs. {stats['min']:,.0f}"
                                    if stats["min"] else "No data", C["green"]),
            ("Past Maximum",        f"Rs. {stats['max']:,.0f}"
                                    if stats["max"] else "No data", C["rose"]),
        ]
        if vno:
            rows_data.insert(1, ("Vehicle No", vno, C["purple"]))

        for label, val, col in rows_data:
            r = tk.Frame(b1, bg=C["card"])
            r.pack(fill="x", pady=2)
            tk.Label(r, text=label, bg=C["card"], fg=C["text3"],
                     font=F["label"], width=22, anchor="w").pack(side="left")
            tk.Label(r, text=val, bg=C["card"], fg=col,
                     font=("Segoe UI", 9, "bold")).pack(side="left")

        # Reasons
        b2 = sec("📋  ANALYSIS REASONS", v_col)
        for reason in result["reasons"]:
            r = tk.Frame(b2, bg=C["card"])
            r.pack(fill="x", pady=2)
            tk.Label(r, text="  •", bg=C["card"], fg=v_col,
                     font=F["body"]).pack(side="left")
            tk.Label(r, text=f"  {reason}", bg=C["card"], fg=C["text"],
                     font=F["body"], wraplength=750,
                     justify="left").pack(side="left")

        # Recommendations
        b3 = sec("💡  RECOMMENDATIONS", C["purple"])
        for rec in result["recommendations"]:
            r = tk.Frame(b3, bg=C["card"])
            r.pack(fill="x", pady=2)
            tk.Label(r, text="  →", bg=C["card"], fg=C["purple"],
                     font=F["body"]).pack(side="left")
            tk.Label(r, text=f"  {rec}", bg=C["card"], fg=C["text"],
                     font=F["body"], wraplength=750,
                     justify="left").pack(side="left")

    def _check_bill(self, svc, amount, vno=""):
        """Compare bill amount against past records for same service type."""

        # Fetch past records for this service type
        past = db_read("""
            SELECT CAST(amount AS REAL) FROM maintenance
            WHERE service_type=? AND CAST(amount AS REAL) > 0
            ORDER BY date DESC""", (svc,))
        amounts = [r[0] for r in past if r[0] and r[0] > 0]

        stats = {
            "count": len(amounts),
            "avg":   round(sum(amounts)/len(amounts), 0) if amounts else None,
            "min":   round(min(amounts), 0) if amounts else None,
            "max":   round(max(amounts), 0) if amounts else None,
        }

        reasons = []
        recommendations = []
        verdict = "NORMAL"

        # ── Expected cost ranges per service type ───
        EXPECTED = {
            "TYRE":                                    (3000,  25000),
            "BATTERY":                                 (3000,  15000),
            "TINKERING WORK":                          (2000,  30000),
            "TYRE RE-BUTTON":                          (500,   5000),
            "DYNAMO WORK":                             (2000,  15000),
            "CLUTCH PLATE & COVER ASSEMBLY CHANGE WORK": (5000, 25000),
            "WATER PUMP":                              (2000,  12000),
            "RADIATOR SERVICE":                        (2000,  15000),
            "AIR DRYER WORK":                          (1000,  8000),
            "WIRING WORK":                             (1000,  20000),
            "OIL FILTER, DIESEL FILTER & AIR FILTER CHANGING WORK": (500, 5000),
            "DIESEL FILTER & KUTTY FILTER CLEANING WORK": (300, 3000),
            "SELF MOTOR SERVICE":                      (2000,  12000),
            "FULL PAINTING WORK FOR FC PURPOSE":       (15000, 80000),
            "FAN BELT & COMPRESSOR CHANGE WORK":       (2000,  15000),
            "MISCELLANEOUS REPAIR WORKS":              (500,   50000),
        }

        exp_min, exp_max = EXPECTED.get(svc, (500, 100000))

        # ── Rule 1: Compare with expected range ─────
        if amount < exp_min:
            reasons.append(
                f"Amount Rs.{amount:,.0f} is below typical range "
                f"(Rs.{exp_min:,.0f} – Rs.{exp_max:,.0f}) for {svc}")
            recommendations.append("Verify if service was actually completed fully")
            recommendations.append("Check if parts/labour are included in this amount")
            verdict = "SUSPICIOUS"
        elif amount > exp_max:
            reasons.append(
                f"Amount Rs.{amount:,.0f} exceeds typical range "
                f"(Rs.{exp_min:,.0f} – Rs.{exp_max:,.0f}) for {svc}")
            recommendations.append("Request itemised bill from vendor")
            recommendations.append("Get a second quote from another vendor")
            verdict = "OVERPRICED"
        else:
            reasons.append(
                f"Amount Rs.{amount:,.0f} is within typical range "
                f"(Rs.{exp_min:,.0f} – Rs.{exp_max:,.0f}) for {svc}")

        # ── Rule 2: Compare with past DB records ────
        if amounts:
            avg = stats["avg"]
            if amount > avg * 1.5:
                pct = round((amount - avg) / avg * 100)
                reasons.append(
                    f"Amount is {pct}% above your fleet's average "
                    f"(Rs.{avg:,.0f}) for this service")
                recommendations.append(
                    f"Past average for {svc} in your fleet: Rs.{avg:,.0f} — "
                    "negotiate with vendor")
                if verdict == "NORMAL":
                    verdict = "SUSPICIOUS"
            elif amount < avg * 0.5:
                reasons.append(
                    f"Amount is significantly below your fleet average "
                    f"(Rs.{avg:,.0f}) — verify service quality")
                if verdict == "NORMAL":
                    verdict = "SUSPICIOUS"
            else:
                reasons.append(
                    f"Consistent with your fleet's past average "
                    f"(Rs.{avg:,.0f}) for {svc}")
        else:
            reasons.append(
                f"No past records found for {svc} — "
                "cannot compare with fleet history")
            recommendations.append(
                "This is the first record for this service type — "
                "save it to build comparison data")

        # ── Rule 3: Vehicle-specific check ──────────
        if vno:
            vno_past = db_read("""
                SELECT CAST(amount AS REAL) FROM maintenance
                WHERE v_no=? AND service_type=?
                AND CAST(amount AS REAL) > 0""", (vno, svc))
            vno_amounts = [r[0] for r in vno_past if r[0]]
            if vno_amounts:
                vno_avg = sum(vno_amounts) / len(vno_amounts)
                if amount > vno_avg * 1.4:
                    reasons.append(
                        f"For Bus {vno} specifically, past average for {svc} "
                        f"was Rs.{vno_avg:,.0f} — this bill is higher")
                    if verdict == "NORMAL":
                        verdict = "SUSPICIOUS"
                else:
                    reasons.append(
                        f"Consistent with Bus {vno}'s past bills "
                        f"for {svc} (avg Rs.{vno_avg:,.0f})")

        # ── Default recommendations ──────────────────
        if verdict == "NORMAL" and not recommendations:
            recommendations.append("Bill appears reasonable — safe to approve")
            recommendations.append("Keep the original invoice for records")
        elif verdict in ("SUSPICIOUS", "OVERPRICED"):
            recommendations.append("Always get an itemised bill showing parts + labour separately")
            recommendations.append("Compare with at least 2 vendors before approving large bills")

        return {
            "verdict":         verdict,
            "stats":           stats,
            "reasons":         reasons,
            "recommendations": recommendations,
        }

    # ══════════════════════════════════════════════════
    #  MONTHLY PDF REPORT
    # ══════════════════════════════════════════════════
    def _generate_monthly_pdf(self, s=None):
        if s is None:
            s = self._generate_summary_data()

        month_label = datetime.now().strftime("%B %Y")
        fname = f"MonthlyReport_{datetime.now().strftime('%Y_%m')}.pdf"
        fpath = os.path.join(os.getcwd(), fname)

        from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                         Table, TableStyle, HRFlowable)
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.lib.units import cm
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

        doc = SimpleDocTemplate(fpath, pagesize=A4,
                                rightMargin=2*cm, leftMargin=2*cm,
                                topMargin=2*cm, bottomMargin=2*cm)
        story = []
        W = 17 * cm  # usable width

        # ── Styles ──────────────────────────────────
        def ps(name, size, bold=False, color="#1e293b",
               align=TA_LEFT, space_after=6):
            return ParagraphStyle(name,
                fontSize=size,
                fontName="Helvetica-Bold" if bold else "Helvetica",
                textColor=colors.HexColor(color),
                alignment=align,
                spaceAfter=space_after,
                leading=size * 1.4)

        title_s   = ps("title",  20, True,  "#7c3aed", TA_CENTER, 4)
        sub_s     = ps("sub",     9, False, "#64748b",  TA_CENTER, 16)
        sec_s     = ps("sec",    11, True,  "#ffffff",  TA_LEFT,   0)
        body_s    = ps("body",    9, False, "#1e293b",  TA_LEFT,   4)
        bold_s    = ps("bold",    9, True,  "#1e293b",  TA_LEFT,   4)
        green_s   = ps("green",   9, True,  "#10b981",  TA_LEFT,   4)
        red_s     = ps("red",     9, True,  "#f43f5e",  TA_LEFT,   4)
        amber_s   = ps("amber",   9, True,  "#f59e0b",  TA_LEFT,   4)
        footer_s  = ps("footer",  7, False, "#94a3b8",  TA_CENTER, 0)

        def section_header(title, color="#7c3aed"):
            tbl = Table([[Paragraph(f"  {title}", sec_s)]], colWidths=[W])
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0,0), (-1,-1), colors.HexColor(color)),
                ("TOPPADDING",    (0,0),(-1,-1), 7),
                ("BOTTOMPADDING", (0,0),(-1,-1), 7),
                ("LEFTPADDING",   (0,0),(-1,-1), 8),
            ]))
            return tbl

        def kv_table(rows_data, col1=5*cm, col2=12*cm):
            data = []
            for label, value, val_color in rows_data:
                vs = ps("v", 9, True, val_color, TA_LEFT, 0)
                data.append([Paragraph(label, body_s),
                              Paragraph(str(value), vs)])
            t = Table(data, colWidths=[col1, col2])
            t.setStyle(TableStyle([
                ("BACKGROUND",    (0,0),(-1,-1), colors.HexColor("#f8fafc")),
                ("ROWBACKGROUNDS",(0,0),(-1,-1),
                 [colors.HexColor("#f8fafc"), colors.HexColor("#ffffff")]),
                ("GRID",          (0,0),(-1,-1), 0.3, colors.HexColor("#e2e8f0")),
                ("TOPPADDING",    (0,0),(-1,-1), 5),
                ("BOTTOMPADDING", (0,0),(-1,-1), 5),
                ("LEFTPADDING",   (0,0),(-1,-1), 8),
            ]))
            return t

        # ── Cover ────────────────────────────────────
        story.append(Spacer(1, 0.5*cm))
        story.append(Paragraph("AKDDR TRUST", title_s))
        story.append(Paragraph("Transport Management System", sub_s))
        story.append(HRFlowable(width=W, thickness=2,
                                color=colors.HexColor("#7c3aed")))
        story.append(Spacer(1, 0.2*cm))
        story.append(Paragraph(f"MONTHLY REPORT — {month_label.upper()}",
                                ps("rpt", 14, True, "#1e293b", TA_CENTER, 4)))
        story.append(Paragraph(
            f"Generated by: {self.username}  |  "
            f"Date: {datetime.now().strftime('%d %B %Y  %H:%M')}",
            sub_s))
        story.append(Spacer(1, 0.4*cm))

        # ── 1. Fleet Overview ────────────────────────
        story.append(section_header("1.  FLEET OVERVIEW", "#3b82f6"))
        story.append(Spacer(1, 0.2*cm))
        story.append(kv_table([
            ("Total Buses Registered",  s["total_buses"],    "#3b82f6"),
            ("Total Maintenance Jobs",  s["total_services"], "#3b82f6"),
            ("Total Trip Logs",         s["total_trips"],    "#3b82f6"),
            ("Services This Month",     s["services_this_month"], "#10b981"),
            ("Total Diesel Used (L)",   s["total_diesel"],   "#f59e0b"),
            ("Fleet Avg Mileage (km/L)",s["fleet_avg_mileage"], "#10b981"),
        ]))
        story.append(Spacer(1, 0.4*cm))

        # ── 2. Cost Highlights ───────────────────────
        story.append(section_header("2.  COST HIGHLIGHTS", "#7c3aed"))
        story.append(Spacer(1, 0.2*cm))
        story.append(kv_table([
            ("Total Maintenance Cost",
             f"Rs. {s['total_cost']:,.2f}", "#7c3aed"),
            (f"This Month ({month_label})",
             f"Rs. {s['month_cost']:,.2f}",
             "#f43f5e" if s["month_cost"] > 20000 else "#10b981"),
            ("Highest Cost Vehicle",
             f"{s['top_cost_bus']}  —  Rs. {s['top_cost_amount']:,.0f}", "#f43f5e"),
            ("Most Serviced Vehicle",
             f"{s['most_serviced_bus']}  ({s['most_serviced_count']} services)", "#f59e0b"),
        ]))
        story.append(Spacer(1, 0.2*cm))

        # Top service types table
        if s["common_services"]:
            story.append(Paragraph("Top Service Types:", bold_s))
            svc_data = [["Service Type", "Count"]]
            for svc in s["common_services"]:
                svc_data.append([svc[0], str(svc[1])])
            st = Table(svc_data, colWidths=[13*cm, 4*cm])
            st.setStyle(TableStyle([
                ("BACKGROUND",    (0,0),(-1,0),  colors.HexColor("#ede9fe")),
                ("TEXTCOLOR",     (0,0),(-1,0),  colors.HexColor("#7c3aed")),
                ("FONTNAME",      (0,0),(-1,0),  "Helvetica-Bold"),
                ("FONTSIZE",      (0,0),(-1,-1), 9),
                ("ALIGN",         (1,0),(1,-1),  "CENTER"),
                ("ROWBACKGROUNDS",(0,1),(-1,-1),
                 [colors.HexColor("#f8fafc"), colors.HexColor("#ffffff")]),
                ("GRID",          (0,0),(-1,-1), 0.3, colors.HexColor("#e2e8f0")),
                ("TOPPADDING",    (0,0),(-1,-1), 5),
                ("BOTTOMPADDING", (0,0),(-1,-1), 5),
                ("LEFTPADDING",   (0,0),(-1,-1), 8),
            ]))
            story.append(st)
        story.append(Spacer(1, 0.4*cm))

        # ── 3. Top 3 Issues ──────────────────────────
        story.append(section_header("3.  TOP ISSUES TO ADDRESS", "#f43f5e"))
        story.append(Spacer(1, 0.2*cm))
        issues_list = []
        if s["expired"]:
            issues_list.append((
                f"EXPIRED DOCUMENTS ({len(s['expired'])})",
                ", ".join(set(a["bus"] for a in s["expired"][:5])),
                "#f43f5e"))
        if s["warning30"]:
            issues_list.append((
                f"EXPIRING WITHIN 30 DAYS ({len(s['warning30'])})",
                ", ".join(set(a["bus"] for a in s["warning30"][:5])),
                "#f59e0b"))
        if s["overdue_buses"]:
            issues_list.append((
                f"OVERDUE SERVICE ({len(s['overdue_buses'])} buses)",
                ", ".join(v for v, _ in s["overdue_buses"][:5]),
                "#f43f5e"))
        if s["poor_mileage_buses"]:
            issues_list.append((
                "LOW FUEL EFFICIENCY",
                ", ".join(f"{v} ({a:.1f} km/L)"
                          for v, a in s["poor_mileage_buses"]),
                "#f59e0b"))
        if not issues_list:
            issues_list.append(("NO CRITICAL ISSUES", "Fleet is in good condition", "#10b981"))

        for i, (issue, detail, col) in enumerate(issues_list[:3], 1):
            row_data = [[
                Paragraph(f"{i}.", ps("n", 10, True, col, TA_CENTER, 0)),
                Paragraph(issue,  ps("i", 9,  True, col, TA_LEFT,   0)),
                Paragraph(detail, body_s),
            ]]
            it = Table(row_data, colWidths=[0.8*cm, 5*cm, 11.2*cm])
            it.setStyle(TableStyle([
                ("BACKGROUND",    (0,0),(-1,-1), colors.HexColor("#fff5f5")),
                ("GRID",          (0,0),(-1,-1), 0.3, colors.HexColor("#fecaca")),
                ("TOPPADDING",    (0,0),(-1,-1), 6),
                ("BOTTOMPADDING", (0,0),(-1,-1), 6),
                ("LEFTPADDING",   (0,0),(-1,-1), 6),
                ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
            ]))
            story.append(it)
            story.append(Spacer(1, 0.15*cm))
        story.append(Spacer(1, 0.3*cm))

        # ── 4. Positive Trends ───────────────────────
        story.append(section_header("4.  POSITIVE TRENDS", "#10b981"))
        story.append(Spacer(1, 0.2*cm))
        positives = []
        if s["good_mileage_buses"]:
            for vno, avg in s["good_mileage_buses"]:
                positives.append(f"Bus {vno} — excellent mileage {avg:.1f} km/L")
        if s["fleet_avg_mileage"] >= 7.0:
            positives.append(f"Fleet average mileage is good: {s['fleet_avg_mileage']} km/L")
        if s["services_this_month"] > 0:
            positives.append(f"{s['services_this_month']} maintenance jobs completed this month")
        if not s["expired"] and not s["warning30"]:
            positives.append("All documents (Permit, Insurance, FC) are valid")
        if not positives:
            positives.append("Continue regular maintenance to build positive trends")
        for p in positives:
            story.append(Paragraph(f"  ✓  {p}", green_s))
        story.append(Spacer(1, 0.4*cm))

        # ── 5. Recommendations ───────────────────────
        story.append(section_header("5.  RECOMMENDATIONS", "#f59e0b"))
        story.append(Spacer(1, 0.2*cm))
        recs = []
        if s["expired"]:
            recs.append("Immediately renew all expired Permit, Insurance and FC documents")
        if s["warning30"]:
            recs.append("Schedule document renewals for buses expiring within 30 days")
        if s["overdue_buses"]:
            recs.append(f"Book service appointments for {len(s['overdue_buses'])} overdue buses")
        if s["poor_mileage_buses"]:
            recs.append("Inspect engine, air filter and tyre pressure on low-mileage buses")
        if s["month_cost"] > 50000:
            recs.append(f"Review maintenance budget — this month Rs.{s['month_cost']:,.0f} is high")
        recs.append("Maintain regular 3-month service intervals for all buses")
        recs.append("Log all fuel fills in Running Logs for accurate mileage tracking")
        for i, rec in enumerate(recs, 1):
            story.append(Paragraph(f"  {i}.  {rec}", body_s))
        story.append(Spacer(1, 0.6*cm))

        # ── Footer ───────────────────────────────────
        story.append(HRFlowable(width=W, thickness=1,
                                color=colors.HexColor("#e2e8f0")))
        story.append(Spacer(1, 0.2*cm))
        story.append(Paragraph(
            f"AKDDR TRUST Transport Management System  |  "
            f"Report for {month_label}  |  "
            f"Generated: {datetime.now().strftime('%d %B %Y %H:%M')}  |  "
            f"Confidential",
            footer_s))

        doc.build(story)

        try:
            if sys.platform == "win32": os.startfile(fpath)
            elif sys.platform == "darwin": subprocess.call(["open", fpath])
            else: subprocess.call(["xdg-open", fpath])
        except Exception:
            pass
        messagebox.showinfo("Monthly Report",
                            f"Report saved:\n{fpath}")

    # ══════════════════════════════════════════════════
    #  ROLE SUGGESTION ENGINE
    # ══════════════════════════════════════════════════
    def _suggest_role(self, username):
        """Analyze activity and suggest appropriate role."""
        logs = db_read(
            "SELECT action, timestamp FROM activity_log "
            "WHERE username=? ORDER BY timestamp DESC LIMIT 200",
            (username,))

        if not logs:
            return {
                "suggested_role": "Viewer",
                "confidence":     "Low",
                "reason":         "No activity recorded — assign Viewer until activity is observed",
                "breakdown":      {},
                "current_role":   None,
            }

        # Count action types
        from collections import Counter
        action_counts = Counter(r[0] for r in logs)
        total = len(logs)

        saves       = (action_counts.get("SAVE_BUS", 0) +
                       action_counts.get("SAVE_MAINTENANCE", 0) +
                       action_counts.get("SAVE_TRIP", 0))
        user_mgmt   = (action_counts.get("ADD_USER", 0) +
                       action_counts.get("DELETE_USER", 0) +
                       action_counts.get("RESET_PWD", 0))
        backups     = (action_counts.get("BACKUP", 0) +
                       action_counts.get("RESTORE", 0))
        logins      = action_counts.get("LOGIN", 0)

        # Current role
        cur = db_read("SELECT role FROM users WHERE username=?", (username,))
        current_role = cur[0][0] if cur else "Unknown"

        # Scoring
        admin_score   = 0
        manager_score = 0
        viewer_score  = 0

        # User management → Admin indicator
        if user_mgmt >= 3:
            admin_score += 40
        elif user_mgmt >= 1:
            admin_score += 20

        # Backup/restore → Admin indicator
        if backups >= 2:
            admin_score += 20
        elif backups >= 1:
            admin_score += 10

        # High save activity → Manager indicator
        if saves >= 20:
            manager_score += 40
        elif saves >= 10:
            manager_score += 30
        elif saves >= 3:
            manager_score += 20

        # Login only, no saves → Viewer indicator
        if saves == 0 and logins >= 1:
            viewer_score += 30

        # Low total activity → Viewer
        if total < 5:
            viewer_score += 20

        # Determine suggestion
        scores = {
            "Admin":   admin_score,
            "Manager": manager_score,
            "Viewer":  viewer_score,
        }
        suggested = max(scores, key=scores.get)

        # Confidence
        top_score = scores[suggested]
        if top_score >= 40:
            confidence = "High"
        elif top_score >= 20:
            confidence = "Medium"
        else:
            confidence = "Low"
            suggested  = "Viewer"  # default to least privilege

        # Reason
        reasons = {
            "Admin":   (f"Performed {user_mgmt} user management action(s) and "
                        f"{backups} backup/restore action(s) — "
                        "indicates administrative responsibilities"),
            "Manager": (f"Performed {saves} data entry action(s) — "
                        "active in recording bus, maintenance and trip data"),
            "Viewer":  (f"Primarily login activity ({logins} logins), "
                        f"minimal data entry ({saves} saves) — "
                        "read-only access is appropriate"),
        }

        return {
            "suggested_role": suggested,
            "confidence":     confidence,
            "reason":         reasons[suggested],
            "breakdown": {
                "Total Actions":    total,
                "Data Saves":       saves,
                "User Management":  user_mgmt,
                "Backup/Restore":   backups,
                "Logins":           logins,
            },
            "scores":       scores,
            "current_role": current_role,
        }

    def _suggest_role_popup(self):
        """Show role suggestions for all users or selected user."""
        # Get selected user from table
        sel = self.u_tv.selection()
        target_users = []
        if sel:
            vals = self.u_tv.item(sel[0])["values"]
            target_users = [str(vals[1])]
        else:
            # All users
            all_users = db_read("SELECT username FROM users ORDER BY username")
            target_users = [r[0] for r in all_users]

        if not target_users:
            messagebox.showinfo("Role Suggestion", "No users found.")
            return

        win = tk.Toplevel(self.root)
        win.title("🤖 Role Suggestions")
        win.geometry("720x560")
        win.configure(bg=C["root"])
        win.grab_set()

        tk.Frame(win, bg=C["cyan"], height=4).pack(fill="x")
        hdr = tk.Frame(win, bg=C["topbar"])
        hdr.pack(fill="x")
        tk.Label(hdr, text="🤖  AI Role Suggestion",
                 bg=C["topbar"], fg=C["text"],
                 font=("Segoe UI", 12, "bold")).pack(side="left", padx=20, pady=12)
        tk.Label(hdr,
                 text="Based on activity analysis",
                 bg=C["topbar"], fg=C["text3"],
                 font=F["micro"]).pack(side="right", padx=20)

        canvas = tk.Canvas(win, bg=C["root"], highlightthickness=0)
        sb = ttk.Scrollbar(win, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=C["root"])
        inner.bind("<Configure>",
                   lambda e: canvas.configure(
                       scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        role_colors = {
            "Admin":   C["rose"],
            "Manager": C["blue"],
            "Viewer":  C["green"],
        }
        conf_colors = {
            "High":   C["green"],
            "Medium": C["amber"],
            "Low":    C["text3"],
        }

        for uname in target_users:
            result = self._suggest_role(uname)
            sug    = result["suggested_role"]
            cur    = result["current_role"]
            col    = role_colors.get(sug, C["text2"])
            match  = (sug == cur)

            bg = "#f0fdf4" if match else "#fffbeb"
            border = C["green"] if match else C["amber"]

            cf = tk.Frame(inner, bg=bg,
                          highlightthickness=1, highlightbackground=border)
            cf.pack(fill="x", padx=12, pady=5)
            tk.Frame(cf, bg=col, width=5).pack(side="left", fill="y")
            body = tk.Frame(cf, bg=bg)
            body.pack(side="left", fill="both", expand=True, padx=14, pady=10)

            # Header row
            hrow = tk.Frame(body, bg=bg)
            hrow.pack(fill="x")
            tk.Label(hrow, text=f"👤  {uname}",
                     bg=bg, fg=C["text"],
                     font=("Segoe UI", 11, "bold")).pack(side="left")

            # Current vs suggested
            tk.Label(hrow,
                     text=f"  Current: {cur}  ",
                     bg=role_colors.get(cur, C["text2"]),
                     fg="white", font=F["micro"]).pack(side="left", padx=8)
            arrow = "✓ Same" if match else "→ Change to"
            tk.Label(hrow, text=f"  {arrow}  ",
                     bg=bg, fg=C["text3"],
                     font=F["micro"]).pack(side="left")
            tk.Label(hrow,
                     text=f"  {sug}  ",
                     bg=col, fg="white",
                     font=("Segoe UI", 8, "bold")).pack(side="left")

            # Confidence
            tk.Label(hrow,
                     text=f"  Confidence: {result['confidence']}  ",
                     bg=conf_colors.get(result["confidence"], C["text3"]),
                     fg="white", font=F["micro"]).pack(side="right")

            # Reason
            tk.Label(body, text=f"  {result['reason']}",
                     bg=bg, fg=C["text"],
                     font=F["small"], wraplength=600,
                     justify="left").pack(anchor="w", pady=(4, 4))

            # Stats row
            stats_r = tk.Frame(body, bg=bg)
            stats_r.pack(fill="x")
            for label, val in result["breakdown"].items():
                box = tk.Frame(stats_r, bg=C["card2"],
                               highlightthickness=1,
                               highlightbackground=C["border"])
                box.pack(side="left", padx=(0, 6))
                tk.Label(box, text=f"  {val}  ", bg=C["card2"],
                         fg=col, font=("Segoe UI", 9, "bold")).pack()
                tk.Label(box, text=f"  {label}  ", bg=C["card2"],
                         fg=C["text3"], font=F["micro"]).pack()

            # Apply button (if different)
            if not match and self.can("manage_users"):
                def apply_role(u=uname, r=sug):
                    db_exec("UPDATE users SET role=? WHERE username=?", (r, u))
                    log_action(self.username, "ROLE_CHANGE",
                               f"Changed {u} role to {r} (AI suggestion)")
                    messagebox.showinfo("Role Updated",
                                        f"Role for '{u}' updated to {r}")
                    win.destroy()
                    self._load_users()
                Btn(body, f"✓  Apply: Set {uname} as {sug}",
                    apply_role, bg=col, fg="white").pack(
                    anchor="w", pady=(6, 0))

        Btn(inner, "✕  Close", win.destroy,
            bg=C["rose"]).pack(pady=12, padx=12, anchor="e")

    # ══════════════════════════════════════════════════
    #  USER ACTIVITY AUDIT
    # ══════════════════════════════════════════════════
    def _audit_logs(self):
        """
        Analyze activity_log for suspicious patterns.
        Returns list of {username, issue, risk, detail}
        """
        findings = []
        today = datetime.today()

        # All logs
        all_logs = db_read(
            "SELECT username, action, detail, timestamp "
            "FROM activity_log ORDER BY timestamp DESC")

        if not all_logs:
            return findings

        # Group by user
        from collections import defaultdict
        user_logs = defaultdict(list)
        for row in all_logs:
            user_logs[row[0]].append({
                "action":    row[1],
                "detail":    row[2] or "",
                "timestamp": row[3] or "",
            })

        for username, logs in user_logs.items():
            total = len(logs)

            # ── Rule 1: Excessive saves in short time ──
            # Count saves in last 24 hours
            recent_saves = []
            for log in logs:
                ts = log["timestamp"]
                for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S"):
                    try:
                        dt = datetime.strptime(ts, fmt)
                        if (today - dt).total_seconds() < 86400:
                            if log["action"] in ("SAVE_BUS",
                                                  "SAVE_MAINTENANCE",
                                                  "SAVE_TRIP"):
                                recent_saves.append(log)
                        break
                    except ValueError:
                        pass

            if len(recent_saves) > 20:
                findings.append({
                    "username": username,
                    "issue":    f"Excessive data entry — {len(recent_saves)} saves in 24 hours",
                    "risk":     "HIGH",
                    "detail":   "Possible bulk data manipulation or automated entry",
                    "category": "Excessive Actions"
                })
            elif len(recent_saves) > 10:
                findings.append({
                    "username": username,
                    "issue":    f"High activity — {len(recent_saves)} saves in 24 hours",
                    "risk":     "MEDIUM",
                    "detail":   "Monitor for unusual patterns",
                    "category": "Excessive Actions"
                })

            # ── Rule 2: Multiple logins in short time ──
            login_times = []
            for log in logs:
                if log["action"] == "LOGIN":
                    ts = log["timestamp"]
                    for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S"):
                        try:
                            login_times.append(datetime.strptime(ts, fmt))
                            break
                        except ValueError:
                            pass

            if len(login_times) >= 2:
                login_times.sort(reverse=True)
                # Check rapid logins (< 5 min apart)
                rapid = sum(
                    1 for i in range(1, len(login_times))
                    if (login_times[i-1] - login_times[i]).total_seconds() < 300
                )
                if rapid >= 3:
                    findings.append({
                        "username": username,
                        "issue":    f"Rapid repeated logins — {rapid} logins within 5 minutes",
                        "risk":     "HIGH",
                        "detail":   "Possible brute force or shared credential misuse",
                        "category": "Unusual Behavior"
                    })

            # ── Rule 3: User management by non-admin ──
            mgmt_actions = [l for l in logs
                            if l["action"] in ("ADD_USER","DELETE_USER","RESET_PWD")]
            if mgmt_actions:
                user_role = db_read(
                    "SELECT role FROM users WHERE username=?", (username,))
                role = user_role[0][0] if user_role else "Unknown"
                if role != "Admin":
                    findings.append({
                        "username": username,
                        "issue":    f"Non-admin performed {len(mgmt_actions)} user management action(s)",
                        "risk":     "CRITICAL",
                        "detail":   f"Role: {role} — Actions: "
                                    f"{', '.join(set(l['action'] for l in mgmt_actions))}",
                        "category": "Potential Misuse"
                    })

            # ── Rule 4: Delete actions ──────────────────
            delete_actions = [l for l in logs
                              if l["action"] == "DELETE_USER"]
            if len(delete_actions) >= 3:
                findings.append({
                    "username": username,
                    "issue":    f"Multiple user deletions — {len(delete_actions)} accounts deleted",
                    "risk":     "HIGH",
                    "detail":   "Review if all deletions were authorized",
                    "category": "Potential Misuse"
                })

            # ── Rule 5: Off-hours activity ──────────────
            off_hours = []
            for log in logs:
                ts = log["timestamp"]
                for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S"):
                    try:
                        dt = datetime.strptime(ts, fmt)
                        hour = dt.hour
                        if hour < 6 or hour >= 22:
                            off_hours.append(log)
                        break
                    except ValueError:
                        pass

            if len(off_hours) >= 5:
                findings.append({
                    "username": username,
                    "issue":    f"Off-hours activity — {len(off_hours)} actions between 10PM–6AM",
                    "risk":     "MEDIUM",
                    "detail":   "Verify if after-hours access is authorized",
                    "category": "Unusual Behavior"
                })

            # ── Rule 6: Backup/Restore actions ─────────
            backup_actions = [l for l in logs
                              if l["action"] in ("BACKUP", "RESTORE")]
            if len(backup_actions) >= 3:
                findings.append({
                    "username": username,
                    "issue":    f"Frequent backup/restore — {len(backup_actions)} times",
                    "risk":     "MEDIUM",
                    "detail":   "Multiple restores may indicate data tampering attempts",
                    "category": "Unusual Behavior"
                })

            # ── Rule 7: Inactive user suddenly active ───
            if total >= 2:
                # Check gap between first and last action
                timestamps = []
                for log in logs:
                    ts = log["timestamp"]
                    for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S"):
                        try:
                            timestamps.append(datetime.strptime(ts, fmt))
                            break
                        except ValueError:
                            pass
                if len(timestamps) >= 2:
                    timestamps.sort()
                    gap = (timestamps[-1] - timestamps[-2]).days
                    if gap > 30 and len(recent_saves) > 5:
                        findings.append({
                            "username": username,
                            "issue":    f"Dormant account suddenly active after {gap} days",
                            "risk":     "MEDIUM",
                            "detail":   f"Account was inactive for {gap} days, "
                                        f"now has {len(recent_saves)} recent actions",
                            "category": "Unusual Behavior"
                        })

        # Sort: CRITICAL first
        order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        findings.sort(key=lambda x: order.get(x["risk"], 4))
        return findings

    def _run_log_audit(self):
        """Show audit results in a popup."""
        findings = self._audit_logs()

        win = tk.Toplevel(self.root)
        win.title("User Activity Audit")
        win.geometry("780x580")
        win.configure(bg=C["root"])
        win.grab_set()

        tk.Frame(win, bg=C["rose"], height=4).pack(fill="x")
        hdr = tk.Frame(win, bg=C["topbar"])
        hdr.pack(fill="x")
        tk.Label(hdr, text="🛡  User Activity Audit Report",
                 bg=C["topbar"], fg=C["text"],
                 font=("Segoe UI", 12, "bold")).pack(side="left", padx=20, pady=12)
        tk.Label(hdr,
                 text=datetime.now().strftime("%d %b %Y  %H:%M"),
                 bg=C["topbar"], fg=C["text3"],
                 font=F["micro"]).pack(side="right", padx=20)

        # Summary chips
        sf = tk.Frame(win, bg=C["root"])
        sf.pack(fill="x", padx=16, pady=8)
        critical = sum(1 for f in findings if f["risk"] == "CRITICAL")
        high     = sum(1 for f in findings if f["risk"] == "HIGH")
        medium   = sum(1 for f in findings if f["risk"] == "MEDIUM")
        for count, label, color in [
            (critical, "CRITICAL", C["rose"]),
            (high,     "HIGH",     C["amber"]),
            (medium,   "MEDIUM",   C["blue"]),
            (len(findings), "Total Issues", C["text2"]),
        ]:
            chip = tk.Frame(sf, bg=color)
            chip.pack(side="left", padx=(0, 8))
            tk.Label(chip, text=f"  {count}  ", bg=color, fg="white",
                     font=("Segoe UI", 13, "bold")).pack(side="left")
            tk.Label(chip, text=f" {label}  ", bg=color, fg="white",
                     font=F["small"]).pack(side="left")

        # Scrollable results
        canvas = tk.Canvas(win, bg=C["root"], highlightthickness=0)
        sb = ttk.Scrollbar(win, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=C["root"])
        inner.bind("<Configure>",
                   lambda e: canvas.configure(
                       scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True, padx=0)
        sb.pack(side="right", fill="y")

        def _scroll(e):
            canvas.yview_scroll(int(-1*(e.delta/120)), "units")
        canvas.bind("<Enter>",
                    lambda e: canvas.bind_all("<MouseWheel>", _scroll))
        canvas.bind("<Leave>",
                    lambda e: canvas.unbind_all("<MouseWheel>"))

        if not findings:
            tk.Label(inner,
                     text="✅  No suspicious activity detected. All users behaving normally.",
                     bg=C["root"], fg=C["green"],
                     font=("Segoe UI", 11)).pack(pady=40, padx=20)
        else:
            risk_meta = {
                "CRITICAL": (C["rose"],  "#fff5f5"),
                "HIGH":     (C["amber"], "#fffbeb"),
                "MEDIUM":   (C["blue"],  "#eff6ff"),
            }
            cat_icons = {
                "Excessive Actions": "⚡",
                "Unusual Behavior":  "👁",
                "Potential Misuse":  "🚨",
            }
            # Group by category
            from collections import defaultdict
            by_cat = defaultdict(list)
            for f in findings:
                by_cat[f["category"]].append(f)

            for cat, items in by_cat.items():
                icon = cat_icons.get(cat, "•")
                cat_hdr = tk.Frame(inner, bg=C["card2"],
                                   highlightthickness=1,
                                   highlightbackground=C["border"])
                cat_hdr.pack(fill="x", padx=12, pady=(8, 2))
                tk.Label(cat_hdr,
                         text=f"  {icon}  {cat.upper()}  ({len(items)})",
                         bg=C["card2"], fg=C["text"],
                         font=("Segoe UI", 9, "bold")).pack(
                    side="left", padx=8, pady=6)

                for f in items:
                    col, bg = risk_meta.get(f["risk"],
                                            (C["text2"], C["card2"]))
                    cf = tk.Frame(inner, bg=bg,
                                  highlightthickness=1,
                                  highlightbackground=col)
                    cf.pack(fill="x", padx=20, pady=2)
                    tk.Frame(cf, bg=col, width=5).pack(side="left", fill="y")
                    body = tk.Frame(cf, bg=bg)
                    body.pack(side="left", fill="both",
                              expand=True, padx=12, pady=8)

                    top_r = tk.Frame(body, bg=bg)
                    top_r.pack(fill="x")
                    tk.Label(top_r,
                             text=f"  {f['risk']}  ",
                             bg=col, fg="white",
                             font=("Segoe UI", 7, "bold")).pack(side="left")
                    tk.Label(top_r,
                             text=f"  {f['issue']}",
                             bg=bg, fg=C["text"],
                             font=("Segoe UI", 9, "bold")).pack(side="left")
                    tk.Label(top_r,
                             text=f"  👤 {f['username']}  ",
                             bg=col, fg="white",
                             font=F["micro"]).pack(side="right")
                    if f.get("detail"):
                        tk.Label(body,
                                 text=f"  {f['detail']}",
                                 bg=bg, fg=C["text3"],
                                 font=F["micro"]).pack(anchor="w", pady=(2, 0))

        Btn(inner, "✕  Close", win.destroy,
            bg=C["rose"]).pack(pady=12, padx=12, anchor="e")

    # ══════════════════════════════════════════════════
    #  BACKUP STATUS & HEALTH CHECK
    # ══════════════════════════════════════════════════
    def _show_backup_status(self):
        status = self._analyze_backup_health()

        win = tk.Toplevel(self.root)
        win.title("Backup Status")
        win.geometry("640x560")
        win.configure(bg=C["root"])
        win.grab_set()

        # Header
        risk_col = {
            "LOW":    C["green"],
            "MEDIUM": C["amber"],
            "HIGH":   C["rose"],
        }.get(status["risk"], C["text2"])

        tk.Frame(win, bg=risk_col, height=4).pack(fill="x")
        hdr = tk.Frame(win, bg=C["topbar"])
        hdr.pack(fill="x")
        tk.Label(hdr, text="📊  Backup Health Report",
                 bg=C["topbar"], fg=C["text"],
                 font=("Segoe UI", 12, "bold")).pack(side="left", padx=20, pady=12)
        tk.Label(hdr,
                 text=datetime.now().strftime("%d %b %Y  %H:%M"),
                 bg=C["topbar"], fg=C["text3"],
                 font=F["micro"]).pack(side="right", padx=20)

        body = tk.Frame(win, bg=C["root"])
        body.pack(fill="both", expand=True, padx=16, pady=12)

        # Risk banner
        banner = tk.Frame(body, bg=risk_col)
        banner.pack(fill="x", pady=(0, 10))
        risk_icon = {"LOW": "✅", "MEDIUM": "⚠", "HIGH": "🚨"}.get(
            status["risk"], "ℹ")
        tk.Label(banner,
                 text=f"  {risk_icon}  DATA LOSS RISK: {status['risk']}",
                 bg=risk_col, fg="white",
                 font=("Segoe UI", 13, "bold")).pack(side="left", padx=16, pady=10)
        tk.Label(banner,
                 text=f"  {status['overall']}  ",
                 bg=risk_col, fg="white",
                 font=F["small"]).pack(side="right", padx=16)

        def sec(title, color):
            f = tk.Frame(body, bg=C["card"],
                         highlightthickness=1, highlightbackground=color)
            f.pack(fill="x", pady=(0, 8))
            hf = tk.Frame(f, bg=color)
            hf.pack(fill="x")
            tk.Label(hf, text=f"  {title}", bg=color, fg="white",
                     font=("Segoe UI", 9, "bold")).pack(
                side="left", padx=8, pady=6)
            bf = tk.Frame(f, bg=C["card"])
            bf.pack(fill="x", padx=14, pady=8)
            return bf

        def row(parent, label, value, col=None):
            r = tk.Frame(parent, bg=C["card"])
            r.pack(fill="x", pady=2)
            tk.Label(r, text=f"  {label}", bg=C["card"],
                     fg=C["text3"], font=F["small"],
                     width=28, anchor="w").pack(side="left")
            tk.Label(r, text=value, bg=C["card"],
                     fg=col or C["text"],
                     font=("Segoe UI", 9, "bold")).pack(side="left")

        def bullet(parent, text, color=None):
            r = tk.Frame(parent, bg=C["card"])
            r.pack(fill="x", pady=1)
            tk.Label(r, text="  →", bg=C["card"],
                     fg=color or C["text3"],
                     font=F["small"]).pack(side="left")
            tk.Label(r, text=f"  {text}", bg=C["card"],
                     fg=C["text"], font=F["small"],
                     wraplength=520, justify="left").pack(side="left")

        # ── Backup files ─────────────────────────────
        b1 = sec("📁  BACKUP FILES", C["blue"])
        row(b1, "Backup Folder",
            status["backup_dir"],
            C["blue"] if status["folder_exists"] else C["rose"])
        row(b1, "Total Backups Found",
            str(status["total_backups"]),
            C["green"] if status["total_backups"] >= 3 else C["amber"])
        row(b1, "Latest Backup",
            status["latest_backup"] or "Never",
            C["green"] if status["hours_since_backup"] < 24
            else C["rose"])
        row(b1, "Hours Since Last Backup",
            f"{status['hours_since_backup']:.1f} hours"
            if status["hours_since_backup"] < 9999 else "No backup found",
            C["green"] if status["hours_since_backup"] < 24
            else C["amber"] if status["hours_since_backup"] < 72
            else C["rose"])
        row(b1, "Oldest Backup",
            status["oldest_backup"] or "—")
        row(b1, "Total Backup Size",
            status["total_size_str"])

        # ── Database info ─────────────────────────────
        b2 = sec("🗄  DATABASE STATUS", C["purple"])
        row(b2, "Database File",
            "transport_system.db",
            C["green"] if status["db_exists"] else C["rose"])
        row(b2, "Database Size",
            status["db_size_str"],
            C["text"])
        row(b2, "Total Records",
            str(status["total_records"]),
            C["blue"])
        row(b2, "Last Activity",
            status["last_activity"] or "No activity logged",
            C["text"])
        row(b2, "Auto-Backup",
            "Active (every 30 min)" if status["auto_active"] else "Not started",
            C["green"] if status["auto_active"] else C["amber"])

        # ── Risk assessment ───────────────────────────
        b3 = sec("⚠  RISK ASSESSMENT", risk_col)
        for finding in status["findings"]:
            bullet(b3, finding["msg"],
                   C["rose"] if finding["level"] == "HIGH"
                   else C["amber"] if finding["level"] == "MEDIUM"
                   else C["green"])

        # ── Recommendations ───────────────────────────
        b4 = sec("💡  RECOMMENDATIONS", C["green"])
        for rec in status["recommendations"]:
            bullet(b4, rec, C["green"])

        # Buttons
        bf2 = tk.Frame(body, bg=C["root"])
        bf2.pack(fill="x", pady=(4, 0))
        Btn(bf2, "💾  Backup Now", self._backup_db,
            bg=C["blue"]).pack(side="left", padx=(0, 8))
        Btn(bf2, "✕  Close", win.destroy,
            bg=C["rose"]).pack(side="right")

    def _analyze_backup_health(self):
        """Analyze backup files and DB to assess data loss risk."""
        today = datetime.today()
        result = {
            "risk":             "LOW",
            "overall":          "",
            "folder_exists":    False,
            "total_backups":    0,
            "latest_backup":    None,
            "oldest_backup":    None,
            "hours_since_backup": 9999,
            "total_size_str":   "0 KB",
            "db_exists":        False,
            "db_size_str":      "0 KB",
            "total_records":    0,
            "last_activity":    None,
            "auto_active":      True,
            "backup_dir":       os.path.join(os.getcwd(), "backups"),
            "findings":         [],
            "recommendations":  [],
        }

        # ── Backup folder ────────────────────────────
        backup_dir = os.path.join(os.getcwd(), "backups")
        result["folder_exists"] = os.path.isdir(backup_dir)

        backup_files = []
        if result["folder_exists"]:
            for f in os.listdir(backup_dir):
                if f.endswith(".db"):
                    fp = os.path.join(backup_dir, f)
                    backup_files.append({
                        "name": f,
                        "path": fp,
                        "size": os.path.getsize(fp),
                        "mtime": datetime.fromtimestamp(
                            os.path.getmtime(fp))
                    })
            backup_files.sort(key=lambda x: x["mtime"], reverse=True)

        result["total_backups"] = len(backup_files)

        if backup_files:
            latest = backup_files[0]
            oldest = backup_files[-1]
            result["latest_backup"] = latest["mtime"].strftime(
                "%d %b %Y  %H:%M")
            result["oldest_backup"] = oldest["mtime"].strftime(
                "%d %b %Y  %H:%M")
            result["hours_since_backup"] = (
                today - latest["mtime"]).total_seconds() / 3600
            total_size = sum(f["size"] for f in backup_files)
            result["total_size_str"] = (
                f"{total_size/1024:.1f} KB"
                if total_size < 1024*1024
                else f"{total_size/1024/1024:.2f} MB")

        # ── Database ─────────────────────────────────
        db_path = "transport_system.db"
        result["db_exists"] = os.path.isfile(db_path)
        if result["db_exists"]:
            db_size = os.path.getsize(db_path)
            result["db_size_str"] = (
                f"{db_size/1024:.1f} KB"
                if db_size < 1024*1024
                else f"{db_size/1024/1024:.2f} MB")
            buses    = db_read("SELECT COUNT(*) FROM bus_history")[0][0]
            services = db_read("SELECT COUNT(*) FROM maintenance")[0][0]
            trips    = db_read("SELECT COUNT(*) FROM bus_running")[0][0]
            result["total_records"] = buses + services + trips

        # Last activity from log
        last_log = db_read(
            "SELECT timestamp FROM activity_log "
            "ORDER BY id DESC LIMIT 1")
        if last_log and last_log[0][0]:
            result["last_activity"] = last_log[0][0]

        # ── Risk findings ─────────────────────────────
        findings = []
        recs     = []
        risk_score = 0

        if not result["folder_exists"] or result["total_backups"] == 0:
            findings.append({"level": "HIGH",
                "msg": "No backup files found — complete data loss risk if DB corrupts"})
            recs.append("Create a backup immediately using 'Backup DB' button")
            risk_score += 40

        elif result["hours_since_backup"] > 72:
            h = result["hours_since_backup"]
            findings.append({"level": "HIGH",
                "msg": f"Last backup was {h:.0f} hours ago — data at risk"})
            recs.append("Backup immediately — data added since last backup is unprotected")
            risk_score += 30

        elif result["hours_since_backup"] > 24:
            h = result["hours_since_backup"]
            findings.append({"level": "MEDIUM",
                "msg": f"Last backup was {h:.0f} hours ago — consider backing up"})
            recs.append("Backup daily to minimize data loss window")
            risk_score += 15

        else:
            findings.append({"level": "LOW",
                "msg": f"Recent backup found — data is protected"})

        if result["total_backups"] < 3:
            findings.append({"level": "MEDIUM",
                "msg": f"Only {result['total_backups']} backup(s) — "
                       "insufficient for recovery options"})
            recs.append("Maintain at least 3 backup copies for safety")
            risk_score += 10

        if result["total_backups"] >= 5:
            findings.append({"level": "LOW",
                "msg": f"{result['total_backups']} backups available — good coverage"})

        # Check if backup is older than DB modification
        if result["db_exists"] and backup_files:
            db_mtime = datetime.fromtimestamp(os.path.getmtime(db_path))
            latest_backup_time = backup_files[0]["mtime"]
            if db_mtime > latest_backup_time:
                diff_h = (db_mtime - latest_backup_time).total_seconds() / 3600
                if diff_h > 1:
                    findings.append({"level": "MEDIUM",
                        "msg": f"Database modified {diff_h:.0f} hours after last backup — "
                               "new data not yet backed up"})
                    recs.append("Backup now to protect recent changes")
                    risk_score += 10

        if result["total_records"] > 100 and result["total_backups"] == 0:
            findings.append({"level": "HIGH",
                "msg": f"{result['total_records']} records at risk with no backup"})
            risk_score += 20

        # General recommendations
        recs.append("Store backups on an external drive or cloud storage")
        recs.append("Auto-backup runs every 30 minutes — keep app running during work hours")
        if result["total_backups"] >= 3:
            recs.append("Consider archiving old backups monthly to save space")

        # Final risk level
        if risk_score >= 40:
            result["risk"]    = "HIGH"
            result["overall"] = "Immediate action required"
        elif risk_score >= 15:
            result["risk"]    = "MEDIUM"
            result["overall"] = "Some risk — backup recommended"
        else:
            result["risk"]    = "LOW"
            result["overall"] = "Data is well protected"

        result["findings"]        = findings
        result["recommendations"] = recs
        return result

    # ══════════════════════════════════════════════════
    #  BACKUP & RESTORE
    # ══════════════════════════════════════════════════

    def _backup_db(self):
        import shutil
        from tkinter import filedialog
        os.makedirs("backups", exist_ok=True)
        default = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        dest = filedialog.asksaveasfilename(
            title="Save Backup",
            initialdir=os.path.join(os.getcwd(), "backups"),
            initialfile=default,
            defaultextension=".db",
            filetypes=[("SQLite Database", "*.db"), ("All Files", "*.*")])
        if not dest:
            return
        try:
            shutil.copy2("transport_system.db", dest)
            size_kb = round(os.path.getsize(dest) / 1024, 1)
            messagebox.showinfo("Backup Complete",
                f"Database backed up successfully!\n\n"
                f"File: {os.path.basename(dest)}\n"
                f"Size: {size_kb} KB\n"
                f"Location: {dest}")
        except Exception as e:
            messagebox.showerror("Backup Failed", str(e))

    def _restore_db(self):
        import shutil
        from tkinter import filedialog
        if not messagebox.askyesno("Restore Database",
            "This will REPLACE the current database.\n"
            "All unsaved changes will be lost.\n\n"
            "Are you sure you want to restore?"):
            return
        src = filedialog.askopenfilename(
            title="Select Backup File",
            filetypes=[("SQLite Database", "*.db"), ("All Files", "*.*")])
        if not src:
            return
        # Validate it's a real SQLite file
        try:
            import sqlite3 as _sq
            c = _sq.connect(src)
            c.execute("SELECT name FROM sqlite_master LIMIT 1")
            # Check required tables exist
            tables = {r[0] for r in c.execute(
                "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            c.close()
            required = {"bus_history", "maintenance", "bus_running", "users"}
            missing  = required - tables
            if missing:
                messagebox.showerror("Invalid Backup",
                    f"This file is missing tables: {', '.join(missing)}\n"
                    "Please select a valid backup.")
                return
        except Exception as e:
            messagebox.showerror("Invalid File",
                f"Cannot read this file as a database:\n{e}")
            return
        # Auto-backup current DB before restore
        try:
            import shutil as _sh
            os.makedirs("backups", exist_ok=True)
            auto_name = f"pre_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
            _sh.copy2("transport_system.db",
                      os.path.join("backups", auto_name))
        except Exception:
            pass
        try:
            shutil.copy2(src, "transport_system.db")
            messagebox.showinfo("Restore Complete",
                "Database restored successfully!\n\n"
                "Please restart the application for changes to take effect.")
        except Exception as e:
            messagebox.showerror("Restore Failed", str(e))

    def _auto_backup(self):
        """Silent auto-backup every 30 minutes."""
        import shutil, threading
        def _do():
            try:
                os.makedirs("backups", exist_ok=True)
                # Keep only last 5 auto-backups
                existing = sorted([
                    f for f in os.listdir("backups")
                    if f.startswith("auto_")
                ])
                while len(existing) >= 5:
                    os.remove(os.path.join("backups", existing.pop(0)))
                name = f"auto_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
                shutil.copy2("transport_system.db",
                             os.path.join("backups", name))
            except Exception:
                pass
            # Schedule next backup in 30 minutes
            self.root.after(30 * 60 * 1000, self._auto_backup)
        threading.Thread(target=_do, daemon=True).start()


# ══════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════
def _launch():
    root = tk.Tk()
    root.withdraw()
    lw = tk.Toplevel(root)
    la = LoginWindow(lw)
    root.wait_window(lw)
    if la.success:
        log_action(la.username, "LOGIN", f"Role: {la.role}")
        root.deiconify()
        App(root, la.username, la.role)
        root.mainloop()
    else:
        root.destroy()

if __name__ == "__main__":
    init_db()
    _launch()




