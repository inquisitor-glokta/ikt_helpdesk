<div align="center">

# 🎧 IKT Helpdesk

**Interni sistem za prijavu i praćenje IKT problema, spreman za rad u izolovanoj mreži (offline)**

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
![Offline](https://img.shields.io/badge/Offline-bez%20CDN--a-success)
![UI](https://img.shields.io/badge/UI-Srpski%20(lat%20%2F%20ћир)-blue)
![Tamni režim](https://img.shields.io/badge/Tamni%20re%C5%BEim-podr%C5%BEan-181717)
![Odrzavanje](https://img.shields.io/badge/Odr%C5%BEavanje-aktivno-brightgreen)
![Licenca](https://img.shields.io/badge/Licenca-MIT-yellow)

[Mogućnosti](#-mogućnosti) •
[Brzi start](#-brzi-start) •
[Konfiguracija](#-konfiguracija) •
[Arhitektura](#-arhitektura) •
[Produkcija](#-produkcija-na-windows-serveru) •
[Servis](#-waitress-kao-windows-servis) •
[Rešavanje problema](#-rešavanje-problema) •
[Licenca](#-licenca)

</div>

---

<!-
Ovde ubacite snimke ekrana (folder docs/):
<p align="center">
  <img src="docs/prijava.png" width="45%" alt="Prijava tiketa">
  <!-<img src="docs/lista.png" width="45%" alt="Lista tiketa">-->
</p>


## ✨ Mogućnosti

| | Funkcija | Opis |
|:-:|---|---|
| 📝 | **Prijava tiketa** | Bez naloga: jedinica (hijerarhija), kategorija, hitnost, kancelarija, telefon, opis, do 3 priloga |
| 🔎 | **Provera statusa** | Unosom broja tiketa vidi se status i ko ga je preuzeo |
| 🛠 | **Obrada** | Status, prioritet, kategorija, dodela, evidencija rada, interne napomene |
| ⏱ | **SLA** | Rok po prioritetu: 4 / 8 / 24 / 72 h |
| 🔔 | **Živa lista** | Osvežavanje na 10 s uz zvučno obaveštenje |
| 💻 | **Telemetrija** | IP adresa i ime računara sa kog je tiket prijavljen |
| 🏢 | **Organizacija** | Stablo jedinica bez ograničenja dubine |
| 🏷 | **Kategorije** | Uređuje se u aplikaciji, uz standardnu listu od 33 |
| 📊 | **Statistika** | Period, jedinice, kategorije, tehničari, SLA, grafikoni |
| 📤 | **Izvoz** | Excel (`.xlsx`) i PDF radni nalog |
| 💾 | **Bekap** | Automatski dnevni i ručni |
| 🌓 | **Prikaz** | Tamni režim, latinica i ćirilica, štampa |

## 👥 Uloge

| Uloga | Pristup |
|---|---|
| 👤 Zaposleni (bez prijave) | Prijava tiketa i provera statusa |
| 🧑‍💻 IKT tehničar | Lista i obrada tiketa, statistika, organizacija, kategorije |
| 🛡 Sistem administrator | Sve prethodno, plus korisnici, bekap i učitavanje standardnih lista |

> [!NOTE]
> Lista i detalji tiketa vide se samo posle prijave. Neprijavljeni korisnik može da prijavi tiket i proveri status po broju.

## 🚀 Brzi start

> [!IMPORTANT]
> Potreban je Python 3.10 ili noviji.

```powershell
cd ikt_helpdesk

python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

python app.py
```

Aplikacija je dostupna na `http://localhost:8080` (port se menja u `config.ini`).

> [!WARNING]
> Prva prijava: `admin` / `admin123`. Sistem odmah traži promenu lozinke, uradite je pre puštanja u rad.

<details>
<summary><b>📦 Instalacija na serveru bez interneta</b></summary>

<br>

Na računaru sa internetom (ista verzija i arhitektura Pythona):

```powershell
pip download -r requirements.txt -d wheels
```

Na serveru:

```powershell
pip install --no-index --find-links wheels -r requirements.txt
```

</details>

<details>
<summary><b>🎨 Frontend fajlovi (Bootstrap, ikone, Chart.js)</b></summary>

<br>

Preuzmite jednom, iz projektnog foldera, na računaru sa internetom. Zatim prekopirajte `static/` na server.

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
> Svoj zvuk obaveštenja stavite kao `static/audio/notify.mp3`, ima prednost nad `notify.wav`.

</details>

## 🔧 Konfiguracija

Sve je u `config.ini`, a svi ključevi su opcioni.

| Sekcija | Ključevi |
|---|---|
| `[server]` | `host`, `port`, `threads` |
| `[sla]` | `kritican`, `visok`, `normalan`, `nizak` (sati) |
| `[security]` | `login_max_attempts`, `login_window_seconds`, `ticket_max`, `ticket_window_seconds` |
| `[uploads]` | `max_file_mb`, `max_files_per_upload` |
| `[backup]` | `enabled`, `hour`, `keep` |
| `[email]` | `enabled`, `host`, `port`, `use_tls`, `username`, `password`, `from_addr`, `to_addrs` |

## 🧱 Arhitektura

```mermaid
flowchart LR
    B[Browser] -->|HTTP| W[Waitress]
    W --> F[Flask app.py]
    F --> DB[(SQLite)]
    F --> U[uploads/]
    F --> T[Jinja2 šabloni]
    F -.->|nit| BK[backups/]
    F -.->|nit| M[SMTP]
```

<details>
<summary><b>🗄 Šema baze</b></summary>

<br>

```mermaid
erDiagram
    USERS ||--o{ WORK_LOGS : piše
    USERS ||--o{ TICKETS : "dodeljen / rešio"
    DEPARTMENTS ||--o{ DEPARTMENTS : "parent_id"
    DEPARTMENTS ||--o{ TICKETS : sadrži
    TICKETS ||--o{ WORK_LOGS : ima
    TICKETS ||--o{ ATTACHMENTS : ima
    CATEGORIES {
        int id
        string name
        bool active
    }
```

</details>

### 📁 Struktura projekta

```text
ikt_helpdesk/
├── app.py              # modeli, rute, pokretanje (Waitress)
├── config.ini          # podešavanja
├── backup.py           # samostalni bekap
├── pokreni.bat
├── requirements.txt
├── LICENSE
├── templates/          # Jinja2 šabloni
├── static/             # css, js, audio, fontovi
├── uploads/            # prilozi (nastaje sam)
├── backups/            # kopije baze (nastaje sam)
├── logs/               # helpdesk.log (nastaje sam)
├── ikt_helpdesk.db     # SQLite baza
└── secret_key.txt      # ključ sesije
```

## 💻 Produkcija na Windows Serveru

**1. Firewall** (zamenite port onim iz `config.ini`):

```powershell
netsh advfirewall firewall add rule name="IKT Helpdesk" dir=in action=allow protocol=TCP localport=8080
```

**2. Automatski start:** preporučeno je [Windows servis preko NSSM-a](#-waitress-kao-windows-servis). Alternativa je Task Scheduler (okidač „At startup", akcija `pokreni.bat`).

> [!CAUTION]
> Pokrećite samo **jedan** proces aplikacije. Brojači ograničenja i automatski bekap rade u okviru tog procesa. HTTPS nije uključen; ako je potreban, stavite reverse proxy (IIS ili nginx) ispred.

## 🔄 Waitress kao Windows servis

Aplikacija sama pokreće Waitress iz `app.py` (`python app.py`). Za rad kao servis koristi se [NSSM](https://nssm.cc/). Servis treba da pokreće `app.py`, a ne `waitress-serve`, jer se samo tako startuje i automatski dnevni bekap.

U PowerShell-u kao administrator (prilagodite putanje):

```powershell
nssm install IKTHelpdesk "C:\ikt_helpdesk\.venv\Scripts\python.exe" "C:\ikt_helpdesk\app.py"
nssm set IKTHelpdesk AppDirectory "C:\ikt_helpdesk"
nssm set IKTHelpdesk AppStdout "C:\ikt_helpdesk\logs\service.out.log"
nssm set IKTHelpdesk AppStderr "C:\ikt_helpdesk\logs\service.err.log"
nssm set IKTHelpdesk AppRotateFiles 1
nssm set IKTHelpdesk Start SERVICE_AUTO_START
nssm start IKTHelpdesk
```

| Radnja | Komanda |
|---|---|
| Status | `nssm status IKTHelpdesk` |
| Restart (posle nadogradnje) | `nssm restart IKTHelpdesk` |
| Zaustavljanje | `nssm stop IKTHelpdesk` |
| Uklanjanje servisa | `nssm remove IKTHelpdesk confirm` |

> [!TIP]
> Ako se servis ne pokrene, otvorite `logs\service.err.log` i `logs\helpdesk.log`. Najčešći uzrok je zauzet port (`WinError 10013`).

## 💾 Bekap i nadogradnja

- **Bekap:** automatski jednom dnevno i ručno na stranici *Podešavanja → Bekap*. Folder `uploads/` kopirajte zasebno.
- **Restore:** zaustavite aplikaciju, zamenite `ikt_helpdesk.db`, pokrenite ponovo.
- **Nadogradnja:** napravite kopiju baze, zamenite fajlove (ne dirajte bazu, `uploads/`, `secret_key.txt`, `config.ini`) i restartujte. Šema se sama dopunjuje.

## 🧰 Rešavanje problema

| Problem | Rešenje |
|---|---|
| `WinError 10013` | Port je zauzet ili rezervisan, promenite `port` u `config.ini` |
| Nema stilova i ikonica | Nedostaju fajlovi u `static/`, pa <kbd>Ctrl</kbd> + <kbd>F5</kbd> |
| Nema zvuka | Kliknite jednom bilo gde na stranici posle otvaranja |
| Ime računara nije razrešeno | Proverite DNS reverzne zapise i NetBIOS (UDP 137) |
| Prijava blokirana | Sačekajte 5 minuta posle 5 neuspelih pokušaja |
| PDF bez č, ć, đ | Dodajte `DejaVuSans.ttf` i `DejaVuSans-Bold.ttf` u `static/fonts/` |

## 🔒 Bezbednost

- [x] Heširane lozinke, najmanje 8 karaktera, obavezna promena pri prvoj prijavi
- [x] CSRF zaštita na svim formama
- [x] Ograničenja prijave, prijave tiketa i provere statusa
- [x] Prilozi pod nasumičnim imenima, uz ograničenje tipa i veličine
- [ ] HTTPS (potreban reverse proxy)

## 📜 Licenca

Projekat je objavljen pod [MIT licencom](LICENSE). Slobodno ga koristite, menjajte i distribuirajte, uz zadržavanje napomene o autorskim pravima.

---

<div align="center">

Napravljeno za IKT odsek • Flask • SQLite • Waitress

</div>
