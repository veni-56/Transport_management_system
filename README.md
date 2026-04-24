# 🚌 AKDDR TRUST — Transport Management System

A comprehensive desktop application for managing bus fleet operations, built with Python (Tkinter + SQLite).

## Features

- **Login & Security** — bcrypt password hashing, role-based access (Admin / Manager / Viewer)
- **Dashboard** — Live KPI cards, maintenance cost charts, fuel usage trends
- **Bus History** — Register and manage all fleet vehicles
- **Maintenance** — Track service records with 16 service types, bill preview, PDF download
- **Running Logs** — Daily fuel and trip mileage tracking
- **View Record** — Full service history with date range filter + Audit PDF report
- **Alerts** — Document expiry warnings (Permit, Insurance, FC) + Smart anomaly detection
- **Activity Log** — Track all user actions with audit capability
- **User Management** — Add/edit/delete users, AI role suggestion
- **Analysis** — Predictive maintenance, fuel efficiency, cost reduction, health score, next service prediction
- **Backup & Restore** — Manual + auto backup every 30 minutes

## Tech Stack

- Python 3.x
- Tkinter (GUI)
- SQLite (Database)
- ReportLab (PDF generation)
- Matplotlib (Charts)
- bcrypt (Password hashing)

## Installation

```bash
# Clone the repository
git clone https://github.com/veni-56/Transport_management_system.git
cd Transport_management_system

# Install dependencies
pip install reportlab matplotlib bcrypt

# Run the application
python transport.py
```

## Default Login

| Username | Password | Role |
|----------|----------|------|
| admin    | admin123 | Admin |
| manager  | mgr123   | Manager |

## Screenshots

- Login page with secure authentication
- Dashboard with real-time analytics
- Maintenance tracking with PDF bill generation
- Vehicle health score and Continue/Replace decision report

## License

This project is for educational and organizational use by AKDDR TRUST.
