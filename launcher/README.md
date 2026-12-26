# Eagle Vision AI Desktop Launcher

The Windows launcher controls the local Eagle Vision Admin / Investigator Dashboard.

- Run `START_EAGLE_VISION.bat` or the desktop shortcut to open the launcher.
- `START EAGLE VISION` starts Docker Desktop when needed, waits for Docker Engine and FastAPI, checks the `/eagle` frontend, and opens only `http://localhost:8000/eagle`.
- `STOP EAGLE VISION` uses `docker compose stop`; it does not remove containers, volumes, or stored data.
- `RESTART EAGLE VISION`, `OPEN ADMIN DASHBOARD`, and `VIEW LIVE LOGS` operate on the existing Compose project.
- Status checks report Docker Engine, FastAPI, the Eagle Vision frontend, the SQLite database, and Ollama.

Run `launcher\create_desktop_shortcut.ps1` from PowerShell to create or refresh the `EAGLE VISION AI` desktop shortcut and its Eagle Vision logo icon.

The separate Vice Banks launcher uses `launcher\vice_banks.py`. Run `launcher\create_vice_banks_shortcut.ps1` from PowerShell to create the `VICE BANKS LAUNCHER` desktop shortcut, or run `frontend\vice_banks\Open Vice Banks.bat`. It starts the shared Docker services, creates a temporary Cloudflare Quick Tunnel to the Vice Banks root page, waits for the generated HTTPS URL to respond before opening it, and provides a copy-link button for sharing it with other devices. The launcher must remain open and this PC must stay online. The Quick Tunnel URL changes when restarted, and anyone who has the URL can reach the public login page; do not share it publicly. The Docker port is bound to this PC's loopback interface, so public access goes through the Cloudflare tunnel rather than an exposed router port. Stopping or closing this launcher stops only its tunnel; the shared Docker service is left running.

Run the launcher tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest launcher.test_start
.\.venv\Scripts\python.exe -m unittest launcher.test_vice_banks
```
