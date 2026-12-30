<div align="center">

# 🎧 ICT Helpdesk

**Internal system for reporting and tracking ICT issues, ready to run on an isolated (offline) network**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.0-000000?style=for-the-badge&logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![Bootstrap](https://img.shields.io/badge/Bootstrap-5.3-7952B3?style=for-the-badge&logo=bootstrap&logoColor=white)

![Waitress](https://img.shields.io/badge/Server-Waitress-2C5F2D)
![Windows Server](https://img.shields.io/badge/Windows%20Server-0078D4?logo=windows&logoColor=white)
![Jinja2](https://img.shields.io/badge/Jinja2-B41717?logo=jinja&logoColor=white)
![Chart.js](https://img.shields.io/badge/Chart.js-4.4-FF6384?logo=chartdotjs&logoColor=white)
![openpyxl](https://img.shields.io/badge/Excel-openpyxl-217346?logo=microsoftexcel&logoColor=white)
![ReportLab](https://img.shields.io/badge/PDF-ReportLab-C62828)
![Offline](https://img.shields.io/badge/Offline-no%20CDN-success)
![UI](https://img.shields.io/badge/UI-Serbian%20(Latin%20%2F%20Cyrillic)-blue)
![Dark mode](https://img.shields.io/badge/Dark%20mode-supported-181717)
![Maintenance](https://img.shields.io/badge/Maintenance-active-brightgreen)
![License](https://img.shields.io/badge/License-MIT-yellow)

[Features](#-features) •
[Quick start](#-quick-start) •
[Configuration](#-configuration) •
[Architecture](#-architecture) •
[Production](#-production-on-windows-server) •
[Service](#-waitress-as-a-windows-service) •
[Troubleshooting](#-troubleshooting) •
[License](#-license)

</div>

---

<!--
Add screenshots here (docs/ folder):
<p align="center">
  <img src="docs/prijava.png" width="45%" alt="Ticket submission">
  <img src="docs/lista.png" width="45%" alt="Ticket list">
</p>
-->

## ✨ Features

| | Feature | Description |
|:-:|---|---|
| 📝 | **Ticket submission** | No account needed: unit (hierarchy), category, urgency, office, phone, description, up to 3 attachments |
| 🔎 | **Status check** | Enter a ticket number to see its status and who picked it up |
| 🛠 | **Handling** | Status, priority, category, assignment, work log, internal notes |
| ⏱ | **SLA** | Deadline by priority: 4 / 8 / 24 / 72 h |
| 🔔 | **Live list** | Refreshes every 10 s with a sound notification |
| 💻 | **Telemetry** | IP address and hostname of the computer the ticket was submitted from |
| 🏢 | **Organization** | Unit tree with no depth limit |
| 🏷 | **Categories** | Editable in the app, with a standard list of 33 |
| 📊 | **Statistics** | Period, units, categories, technicians, SLA, charts |
| 📤 | **Export** | Excel (`.xlsx`) and PDF work order |
| 💾 | **Backup** | Automatic daily and manual |
| 🌓 | **Display** | Dark mode, Latin and Cyrillic, printing |

## 👥 Roles

| Role | Access |
|---|---|
| 👤 Employee (no login) | Submit tickets and check status |
| 🧑‍💻 ICT technician | Ticket list and handling, statistics, organization, categories |
| 🛡 System administrator | Everything above, plus users, backup and loading standard lists |

> [!NOTE]
> The ticket list and details are visible only after login. An unauthenticated user can submit a ticket and check its status by number.

## 🚀 Quick start

> [!IMPORTANT]
> Python 3.10 or newer is required.

```powershell
cd ikt_helpdesk

python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

python app.py
```

The application is available at `http://localhost:8080` (change the port in `config.ini`).

> [!WARNING]
> First login: `admin` / `admin123`. The system immediately asks for a password change; do it before going live.

<details>
<summary><b>📦 Installation on a server without internet</b></summary>

<br>

On a computer with internet access (same Python version and architecture):

```powershell
pip download -r requirements.txt -d wheels
```

On the server:

```powershell
pip install --no-index --find-links wheels -r requirements.txt
```

</details>

<details>
<summary><b>🎨 Frontend files (Bootstrap, icons, Chart.js)</b></summary>

<br>

Download once, from the project folder, on a computer with internet access. Then copy `static/` to the server.

```powershell
$v = "https://cdn.jsdelivr.net/npm"
New-Item -ItemType Directory -Force static\css\fonts, static\js | Out-Null
iwr "$v/bootstrap@5.3.3/dist/css/bootstrap.min.css" -OutFile static\css\bootstrap.min.css
iwr "$v/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js" -OutFile static\js\bootstrap.bundle.min.js
iwr "$v/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css" -OutFile static\css\bootstrap-icons.min.css
iwr "$v/bootstrap-icons@1.11.3/font/fonts/bootstrap-icons.woff2" -OutFile static\css\fonts\bootstrap-icons.woff2
iwr "$v/bootstrap-icons@1.11.3/font/fonts/bootstrap-icons.woff" -OutFile static\css\fonts\bootstrap-icons.woff
iwr "$v/chart.js@4.4.3/dist/chart.umd.js" -OutFile static\js\chart.umd.min.js
```

> [!TIP]
> Put your own notification sound at `static/audio/notify.mp3`; it takes precedence over `notify.wav`.

</details>

## 🔧 Configuration

Everything is in `config.ini`, and all keys are optional.

| Section | Keys |
|---|---|
| `[server]` | `host`, `port`, `threads` |
| `[sla]` | `kritican`, `visok`, `normalan`, `nizak` (hours) |
| `[security]` | `login_max_attempts`, `login_window_seconds`, `ticket_max`, `ticket_window_seconds` |
| `[uploads]` | `max_file_mb`, `max_files_per_upload` |
| `[backup]` | `enabled`, `hour`, `keep` |
| `[email]` | `enabled`, `host`, `port`, `use_tls`, `username`, `password`, `from_addr`, `to_addrs` |

## 🧱 Architecture

```mermaid
flowchart LR
    B[Browser] -->|HTTP| W[Waitress]
    W --> F[Flask app.py]
    F --> DB[(SQLite)]
    F --> U[uploads/]
    F --> T[Jinja2 templates]
    F -.->|thread| BK[backups/]
    F -.->|thread| M[SMTP]
```

<details>
<summary><b>🗄 Database schema</b></summary>

<br>

```mermaid
erDiagram
    USERS ||--o{ WORK_LOGS : writes
    USERS ||--o{ TICKETS : "assigned / resolved"
    DEPARTMENTS ||--o{ DEPARTMENTS : "parent_id"
    DEPARTMENTS ||--o{ TICKETS : contains
    TICKETS ||--o{ WORK_LOGS : has
    TICKETS ||--o{ ATTACHMENTS : has
    CATEGORIES {
        int id
        string name
        bool active
    }
```

</details>

### 📁 Project structure

```text
ikt_helpdesk/
├── app.py              # models, routes, startup (Waitress)
├── config.ini          # settings
├── backup.py           # standalone backup
├── pokreni.bat
├── requirements.txt
├── LICENSE
├── templates/          # Jinja2 templates
├── static/             # css, js, audio, fonts
├── uploads/            # attachments (created automatically)
├── backups/            # database copies (created automatically)
├── logs/               # helpdesk.log (created automatically)
├── ikt_helpdesk.db     # SQLite database
└── secret_key.txt      # session key
```

## 💻 Production on Windows Server

**1. Firewall** (replace the port with the one from `config.ini`):

```powershell
netsh advfirewall firewall add rule name="IKT Helpdesk" dir=in action=allow protocol=TCP localport=8080
```

**2. Automatic start:** a [Windows service via NSSM](#-waitress-as-a-windows-service) is recommended. The alternative is Task Scheduler (trigger "At startup", action `pokreni.bat`).

> [!CAUTION]
> Run only **one** application process. The rate-limit counters and automatic backup run inside that process. HTTPS is not enabled; if you need it, put a reverse proxy (IIS or nginx) in front.

## 🔄 Waitress as a Windows service

The application starts Waitress itself from `app.py` (`python app.py`). To run it as a service, use [NSSM](https://nssm.cc/). The service must run `app.py`, not `waitress-serve`, because that is the only way the automatic daily backup is started.

In PowerShell as administrator (adjust the paths):

```powershell
nssm install IKTHelpdesk "C:\ikt_helpdesk\.venv\Scripts\python.exe" "C:\ikt_helpdesk\app.py"
nssm set IKTHelpdesk AppDirectory "C:\ikt_helpdesk"
nssm set IKTHelpdesk AppStdout "C:\ikt_helpdesk\logs\service.out.log"
nssm set IKTHelpdesk AppStderr "C:\ikt_helpdesk\logs\service.err.log"
nssm set IKTHelpdesk AppRotateFiles 1
nssm set IKTHelpdesk Start SERVICE_AUTO_START
nssm start IKTHelpdesk
```

| Action | Command |
|---|---|
| Status | `nssm status IKTHelpdesk` |
| Restart (after an upgrade) | `nssm restart IKTHelpdesk` |
| Stop | `nssm stop IKTHelpdesk` |
| Remove the service | `nssm remove IKTHelpdesk confirm` |

> [!TIP]
> If the service does not start, open `logs\service.err.log` and `logs\helpdesk.log`. The most common cause is a port already in use (`WinError 10013`).

## 💾 Backup and upgrade

- **Backup:** automatic once a day, or manual on the *Podešavanja → Bekap* (Settings → Backup) page. Copy the `uploads/` folder separately.
- **Restore:** stop the application, replace `ikt_helpdesk.db`, and start it again.
- **Upgrade:** make a copy of the database, replace the files (do not touch the database, `uploads/`, `secret_key.txt`, `config.ini`) and restart. The schema updates itself.

## 🧰 Troubleshooting

| Problem | Solution |
|---|---|
| `WinError 10013` | The port is in use or reserved; change `port` in `config.ini` |
| No styles or icons | Files are missing in `static/`; add them, then press <kbd>Ctrl</kbd> + <kbd>F5</kbd> |
| No sound | Click anywhere on the page once after opening it |
| Hostname not resolved | Check DNS reverse records and NetBIOS (UDP 137) |
| Login blocked | Wait 5 minutes after 5 failed attempts |
| PDF missing č, ć, đ | Add `DejaVuSans.ttf` and `DejaVuSans-Bold.ttf` to `static/fonts/` |

## 🔒 Security

- [x] Hashed passwords, minimum 8 characters, mandatory change on first login
- [x] CSRF protection on all forms
- [x] Rate limits on login, ticket submission and status checks
- [x] Attachments stored under random names, with type and size limits
- [ ] HTTPS (requires a reverse proxy)

## 📜 License

The project is released under the [MIT license](LICENSE). You are free to use, modify and distribute it, as long as you keep the copyright notice.

***

<div align="center">

Built for the ICT department -  Flask -  SQLite -  Waitress

</div>
