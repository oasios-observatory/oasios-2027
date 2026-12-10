---
document: Scheduled Signal Collection (`docs/scheduling.md`)
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# Scheduled Signal Collection (`docs/scheduling.md`)

OASIOS supports unattended weekly collection strictly limited to **human-reviewed `OPEN` sources** in `config/source_registry.json`.

> **Note:** OASIOS does not install background jobs automatically. A human operator must install and enable the `cron` entry or `systemd` timer below.

## Commands
- **Collect all reviewed sources:**
  ```bash
  python main.py collect --all-reviewed
  ```
  *(Unreviewed, `CONDITIONAL`, and `EXCLUDED` sources are refused. `--allow-unreviewed` is not available on `collect`.)*
- **Inspect weekly coverage & anomalies:**
  ```bash
  python main.py coverage --weeks 8
  ```
- **Inspect open collection alerts:**
  ```bash
  python main.py alerts --status open
  ```

---

## Option 1: Linux `cron` (Weekly on Sunday at 03:00)
Edit your crontab (`crontab -e`):
```cron
0 3 * * 0 cd /home/mike/PycharmProjects/PythonProject && /home/mike/PycharmProjects/PythonProject/.venv/bin/python main.py collect --all-reviewed >> logs/scheduled_collect.log 2>&1
```

---

## Option 2: Linux `systemd` User Service & Timer
Create `~/.config/systemd/user/oasios-collect.service`:
```ini
[Unit]
Description=OASIOS Weekly Reviewed Signal Collection

[Service]
Type=oneshot
WorkingDirectory=/home/mike/PycharmProjects/PythonProject
ExecStart=/home/mike/PycharmProjects/PythonProject/.venv/bin/python main.py collect --all-reviewed
StandardOutput=append:/home/mike/PycharmProjects/PythonProject/logs/scheduled_collect.log
StandardError=append:/home/mike/PycharmProjects/PythonProject/logs/scheduled_collect.log
```

Create `~/.config/systemd/user/oasios-collect.timer`:
```ini
[Unit]
Description=Run OASIOS Reviewed Signal Collection Weekly

[Timer]
OnCalendar=Sun *-*-* 03:00:00
Persistent=true

[Install]
WantedBy=timers.target
```

Enable and verify:
```bash
systemctl --user daemon-reload
systemctl --user enable --now oasios-collect.timer
systemctl --user list-timers oasios-collect.timer
```
