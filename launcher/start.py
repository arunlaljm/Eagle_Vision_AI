import csv
import io
import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from config import (
    BACKEND_HEALTH_TIMEOUT_SECONDS,
    COMPOSE_SERVICE,
    DATABASE_PATH_IN_CONTAINER,
    DEMO_COMPOSE_FILE,
    DOCKER_ENGINE_TIMEOUT_SECONDS,
    EAGLE_DASHBOARD_URL,
    ENV_FILE,
    FRONTEND_URL,
    HEALTH_URL,
    OLLAMA_URL,
    POLL_INTERVAL_SECONDS,
    PROJECT_ROOT,
)


SECRET_ASSIGNMENT_PATTERN = re.compile(
    r"(?i)(\b[\w.-]*(?:password|passwd|secret|token|api[_-]?key|"
    r"authorization|database[_-]?url|credential|private[_-]?key)"
    r"[\w.-]*\b\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
URL_CREDENTIAL_PATTERN = re.compile(r"(?i)(://[^:/\s]+:)[^@\s]+(@)")


class LauncherError(Exception):
    """An expected startup or runtime failure with user-facing guidance."""


def sanitize_output(value):
    value = SECRET_ASSIGNMENT_PATTERN.sub(r"\1[REDACTED]", str(value))
    return URL_CREDENTIAL_PATTERN.sub(r"\1[REDACTED]\2", value)


def notify(progress, message):
    if progress:
        progress(message)


def hidden_console_flags():
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_command(command, *, timeout=60):
    try:
        return subprocess.run(
            command,
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            creationflags=hidden_console_flags(),
        )
    except subprocess.TimeoutExpired as error:
        raise LauncherError(
            "The command timed out: {0}".format(command[0])
        ) from error
    except OSError as error:
        raise LauncherError(
            "Could not run {0}: {1}".format(command[0], error)
        ) from error


def _registry_path(value):
    if not value:
        return None
    value = str(value).strip()
    if value.startswith('"'):
        closing_quote = value.find('"', 1)
        if closing_quote > 0:
            value = value[1:closing_quote]
    else:
        executable_match = re.match(
            r"(?i)^(.+?\.exe)(?:,\d+)?(?:\s|$)",
            value,
        )
        if executable_match:
            value = executable_match.group(1)
    return Path(os.path.expandvars(value))


def _registry_install_locations():
    try:
        import winreg
    except ImportError:
        return []

    uninstall_keys = (
        (winreg.HKEY_CURRENT_USER,
         r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE,
         r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE,
         r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    locations = []
    for hive, registry_path in uninstall_keys:
        try:
            root_key = winreg.OpenKey(hive, registry_path)
        except OSError:
            continue
        try:
            for index in range(winreg.QueryInfoKey(root_key)[0]):
                try:
                    entry_key = winreg.OpenKey(
                        root_key,
                        winreg.EnumKey(root_key, index),
                    )
                except OSError:
                    continue
                try:
                    try:
                        display_name = winreg.QueryValueEx(
                            entry_key,
                            "DisplayName",
                        )[0]
                    except OSError:
                        display_name = ""
                    if "docker desktop" not in str(display_name).casefold():
                        continue
                    for name in ("InstallLocation", "InstallPath", "DisplayIcon"):
                        try:
                            location = _registry_path(
                                winreg.QueryValueEx(entry_key, name)[0]
                            )
                        except OSError:
                            continue
                        if location:
                            locations.append(location)
                finally:
                    winreg.CloseKey(entry_key)
        finally:
            winreg.CloseKey(root_key)

    vendor_keys = (
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Docker Inc.\Docker Desktop"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Docker Inc.\Docker Desktop"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Docker Inc.\Docker"),
    )
    for hive, registry_path in vendor_keys:
        try:
            vendor_key = winreg.OpenKey(hive, registry_path)
        except OSError:
            continue
        try:
            for name in ("InstallLocation", "InstallPath"):
                try:
                    location = _registry_path(
                        winreg.QueryValueEx(vendor_key, name)[0]
                    )
                except OSError:
                    continue
                if location:
                    locations.append(location)
        finally:
            winreg.CloseKey(vendor_key)
    return _unique_paths(locations)


def _unique_paths(paths):
    unique = []
    seen = set()
    for path in paths:
        if not path:
            continue
        path = Path(os.path.expandvars(os.path.expanduser(str(path))))
        key = os.path.normcase(str(path))
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def _docker_installation_paths():
    locations = []
    for base in (
        os.environ.get("ProgramW6432"),
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
    ):
        if base:
            locations.extend((
                Path(base) / "Docker" / "Docker",
                Path(base) / "DockerDesktop",
            ))
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        locations.extend((
            Path(local_app_data) / "Programs" / "DockerDesktop",
            Path(local_app_data) / "Programs" / "Docker" / "Docker",
            Path(local_app_data) / "Docker Desktop",
            Path(local_app_data) / "Docker" / "Docker",
        ))
    locations.append(
        Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "DockerDesktop"
    )
    locations.extend(_registry_install_locations())
    return _unique_paths(locations)


def find_docker_cli():
    executable = shutil.which("docker") or shutil.which("docker.exe")
    if executable:
        return Path(executable)

    candidates = [
        Path(os.environ.get("ProgramData", r"C:\ProgramData"))
        / "DockerDesktop" / "version-bin" / "docker.exe"
    ]
    for base in (
        os.environ.get("ProgramW6432"),
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
    ):
        if base:
            candidates.append(Path(base) / "Docker Toolbox" / "docker.exe")
    for location in _docker_installation_paths():
        if location.name.casefold() == "docker.exe":
            candidates.append(location)
        elif location.name.casefold().endswith(".exe"):
            candidates.extend((
                location.parent / "resources" / "bin" / "docker.exe",
                location.parent / "resources" / "docker.exe",
                location.parent / "bin" / "docker.exe",
            ))
        else:
            candidates.extend((
                location / "resources" / "bin" / "docker.exe",
                location / "resources" / "docker.exe",
                location / "bin" / "docker.exe",
                location / "docker.exe",
            ))
    return next((candidate for candidate in candidates if candidate.is_file()), None)


def find_docker_desktop(docker_cli=None):
    locations = _docker_installation_paths()
    if docker_cli:
        cli_path = Path(docker_cli)
        if (
            cli_path.parent.name.casefold() == "bin"
            and cli_path.parent.parent.name.casefold() == "resources"
        ):
            locations.insert(0, cli_path.parent.parent.parent)
    candidates = []
    for location in locations:
        if location.name.casefold() == "docker desktop.exe":
            candidates.append(location)
        else:
            candidates.extend((
                location / "Docker Desktop.exe",
                location / "Docker" / "Docker Desktop.exe",
            ))
    return next((path for path in candidates if path.is_file()), None)


def is_docker_desktop_running():
    try:
        result = subprocess.run(
            [
                "tasklist",
                "/FI",
                "IMAGENAME eq Docker Desktop.exe",
                "/FO",
                "CSV",
                "/NH",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
            creationflags=hidden_console_flags(),
        )
    except subprocess.TimeoutExpired as error:
        raise LauncherError(
            "Timed out while checking whether Docker Desktop is running."
        ) from error
    except OSError as error:
        raise LauncherError(
            "Could not check whether Docker Desktop is running: {0}".format(error)
        ) from error
    if result.returncode != 0:
        raise LauncherError("Could not check whether Docker Desktop is running.")
    return any(
        row and row[0].casefold() == "docker desktop.exe"
        for row in csv.reader(io.StringIO(result.stdout))
    )


def docker_engine_status(docker_exe):
    try:
        result = run_command([str(docker_exe), "info"], timeout=10)
    except LauncherError as error:
        return False, str(error)
    if result.returncode == 0:
        return True, ""
    return False, (result.stderr or result.stdout).strip()


def wait_for_docker_engine(docker_exe, progress=None):
    notify(progress, "Waiting for Docker Engine to become ready...")
    deadline = time.monotonic() + DOCKER_ENGINE_TIMEOUT_SECONDS
    last_error = ""
    while time.monotonic() < deadline:
        ready, last_error = docker_engine_status(docker_exe)
        if ready:
            notify(progress, "Docker Engine is ready.")
            return
        time.sleep(min(POLL_INTERVAL_SECONDS, max(0, deadline - time.monotonic())))
    detail = "\n{0}".format(last_error) if last_error else ""
    raise LauncherError(
        "Docker Engine did not become ready within {0} seconds.{1}"
        .format(DOCKER_ENGINE_TIMEOUT_SECONDS, detail)
    )


def ensure_docker_engine(docker_exe, desktop_exe, progress=None):
    engine_ready, last_error = docker_engine_status(docker_exe)
    if desktop_exe and not is_docker_desktop_running():
        notify(progress, "Starting Docker Desktop...")
        try:
            subprocess.Popen(
                [str(desktop_exe)],
                cwd=str(PROJECT_ROOT),
                close_fds=True,
                creationflags=hidden_console_flags(),
            )
        except OSError as error:
            raise LauncherError(
                "Docker Desktop could not be started: {0}".format(error)
            ) from error
    if engine_ready:
        notify(progress, "Docker Engine is ready.")
        return
    if not desktop_exe:
        detail = "\n{0}".format(last_error) if last_error else ""
        raise LauncherError(
            "Docker Engine is unavailable and Docker Desktop could not be located."
            "{0}".format(detail)
        )
    wait_for_docker_engine(docker_exe, progress)


def check_project_files():
    if not DEMO_COMPOSE_FILE.is_file():
        raise LauncherError(
            "The Docker Compose file was not found: {0}".format(DEMO_COMPOSE_FILE)
        )
    if not ENV_FILE.is_file():
        raise LauncherError(
            "The required backend/.env file is missing. Restore the existing "
            "environment configuration before starting the application."
        )


def compose_command(docker_exe, *arguments):
    return [
        str(docker_exe),
        "compose",
        "-f",
        str(DEMO_COMPOSE_FILE),
        *arguments,
    ]


def compose_service_container_id(docker_exe):
    result = run_command(
        compose_command(docker_exe, "ps", "-q", COMPOSE_SERVICE),
        timeout=30,
    )
    if result.returncode != 0:
        raise LauncherError("Docker Compose could not inspect the application service.")
    return result.stdout.strip().splitlines()[0] if result.stdout.strip() else ""


def compose_service_is_healthy(docker_exe):
    container_id = compose_service_container_id(docker_exe)
    if not container_id:
        return False
    result = run_command(
        [
            str(docker_exe),
            "inspect",
            "--format={{.Config.Labels.eagle_vision_mode}}|{{.State.Health.Status}}",
            container_id,
        ],
        timeout=15,
    )
    return result.returncode == 0 and result.stdout.strip() == "demo|healthy"


def compose_service_has_loopback_binding(docker_exe):
    container_id = compose_service_container_id(docker_exe)
    if not container_id:
        return False
    result = run_command(
        [
            str(docker_exe),
            "inspect",
            "--format={{json .HostConfig.PortBindings}}",
            container_id,
        ],
        timeout=15,
    )
    if result.returncode != 0:
        raise LauncherError("Docker could not inspect the application port binding.")
    try:
        port_bindings = json.loads(result.stdout).get("8000/tcp", [])
    except (AttributeError, json.JSONDecodeError) as error:
        raise LauncherError(
            "Docker returned invalid application port binding information."
        ) from error
    return bool(port_bindings) and all(
        binding.get("HostIp") == "127.0.0.1" for binding in port_bindings
    )


def url_is_accessible(url):
    try:
        with urlopen(url, timeout=5) as response:
            return 200 <= response.status < 300
    except (HTTPError, URLError, TimeoutError, OSError):
        return False


def backend_is_healthy():
    return url_is_accessible(HEALTH_URL)


def frontend_is_accessible():
    return url_is_accessible(FRONTEND_URL)


def wait_for_backend(progress=None):
    notify(progress, "Waiting for the FastAPI backend health check...")
    deadline = time.monotonic() + BACKEND_HEALTH_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if backend_is_healthy():
            notify(progress, "FastAPI backend is healthy.")
            return
        time.sleep(min(POLL_INTERVAL_SECONDS, max(0, deadline - time.monotonic())))
    raise LauncherError(
        "FastAPI did not return a successful response from /health within "
        "{0} seconds. Review the live service logs."
        .format(BACKEND_HEALTH_TIMEOUT_SECONDS)
    )


def wait_for_frontend(progress=None):
    notify(progress, "Verifying the Eagle Vision Admin Frontend...")
    deadline = time.monotonic() + BACKEND_HEALTH_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if frontend_is_accessible():
            notify(progress, "Eagle Vision Admin Frontend is accessible.")
            return
        time.sleep(min(POLL_INTERVAL_SECONDS, max(0, deadline - time.monotonic())))
    raise LauncherError(
        "The Eagle Vision Admin Frontend was not accessible at {0}."
        .format(FRONTEND_URL)
    )


def start_application(progress=None):
    check_project_files()
    docker_exe = find_docker_cli()
    if not docker_exe:
        raise LauncherError(
            "Docker CLI was not found. Install or repair Docker Desktop, then retry."
        )
    desktop_exe = find_docker_desktop(docker_exe)
    notify(progress, "Checking Docker Desktop and Docker Engine...")
    ensure_docker_engine(docker_exe, desktop_exe, progress)

    compose_check = run_command(
        [str(docker_exe), "compose", "version"],
        timeout=15,
    )
    if compose_check.returncode != 0:
        raise LauncherError(
            "Docker Compose is unavailable. Update Docker Desktop and verify "
            "the Compose v2 plugin."
        )

    if not (
        compose_service_is_healthy(docker_exe)
        and backend_is_healthy()
        and frontend_is_accessible()
    ):
        notify(progress, "Starting the Eagle Vision Docker Compose services...")
        result = run_command(
            compose_command(docker_exe, "up", "-d", "--build"),
            timeout=1800,
        )
        if result.returncode != 0:
            raise LauncherError(
                "Docker Compose could not start the Eagle Vision services. "
                "Review VIEW LIVE LOGS and check Docker Desktop."
            )
    else:
        notify(progress, "Eagle Vision services are already running.")

    wait_for_backend(progress)
    wait_for_frontend(progress)
    return docker_exe


def open_admin_dashboard(progress=None):
    if not backend_is_healthy():
        raise LauncherError(
            "The FastAPI backend is not healthy. Start Eagle Vision before "
            "opening the Admin Dashboard."
        )
    if not frontend_is_accessible():
        raise LauncherError(
            "The Eagle Vision Admin Frontend is not accessible at {0}."
            .format(FRONTEND_URL)
        )
    notify(progress, "Opening the Eagle Vision Admin Dashboard...")
    try:
        opened = webbrowser.open(EAGLE_DASHBOARD_URL, new=2)
    except webbrowser.Error as error:
        raise LauncherError(
            "Could not open the Eagle Vision Admin Dashboard: {0}".format(error)
        ) from error
    if not opened:
        raise LauncherError(
            "Windows could not open the Eagle Vision Admin Dashboard in a browser."
        )


def start_and_open_dashboard(progress=None):
    start_application(progress)
    open_admin_dashboard(progress)


def stop_application(progress=None):
    docker_exe = find_docker_cli()
    if not docker_exe:
        raise LauncherError("Docker CLI was not found; the services could not be stopped.")
    ready, detail = docker_engine_status(docker_exe)
    if not ready:
        raise LauncherError(
            "Docker Engine is unavailable; the services could not be stopped."
            + ("\n" + detail if detail else "")
        )
    notify(progress, "Stopping Eagle Vision services without removing stored data...")
    result = run_command(
        compose_command(docker_exe, "stop"),
        timeout=120,
    )
    if result.returncode != 0:
        raise LauncherError(
            "Docker Compose could not stop the services. Review Docker Desktop."
        )
    notify(progress, "Eagle Vision services stopped. Stored data was preserved.")


def restart_application(progress=None):
    docker_exe = find_docker_cli()
    if not docker_exe:
        raise LauncherError("Docker CLI was not found; the services could not be restarted.")
    desktop_exe = find_docker_desktop(docker_exe)
    ensure_docker_engine(docker_exe, desktop_exe, progress)
    notify(progress, "Restarting Eagle Vision Docker Compose services...")
    result = run_command(
        compose_command(docker_exe, "restart"),
        timeout=180,
    )
    if result.returncode != 0:
        raise LauncherError(
            "Docker Compose could not restart the services. Start Eagle Vision "
            "and review VIEW LIVE LOGS."
        )
    wait_for_backend(progress)
    wait_for_frontend(progress)
    return docker_exe


def database_is_healthy(docker_exe, container_id):
    query = (
        "import sqlite3; "
        "db=sqlite3.connect('file:{0}?mode=ro', uri=True); "
        "db.execute('SELECT 1').fetchone(); db.close()"
    ).format(DATABASE_PATH_IN_CONTAINER)
    result = run_command(
        [
            str(docker_exe),
            "exec",
            container_id,
            "python",
            "-c",
            query,
        ],
        timeout=15,
    )
    return result.returncode == 0


def ollama_is_available():
    return url_is_accessible(OLLAMA_URL)


def get_monitor_statuses():
    docker_exe = find_docker_cli()
    engine_ready = False
    if docker_exe:
        engine_ready, _detail = docker_engine_status(docker_exe)

    statuses = {
        "Docker Engine": "RUNNING" if engine_ready else "UNAVAILABLE",
        "FastAPI Backend": "HEALTHY" if backend_is_healthy() else "UNAVAILABLE",
        "Eagle Vision Admin Frontend": (
            "ACCESSIBLE" if frontend_is_accessible() else "UNAVAILABLE"
        ),
        "Database": "UNAVAILABLE",
        "Ollama AI Service": "AVAILABLE" if ollama_is_available() else "UNAVAILABLE",
    }
    if engine_ready:
        try:
            container_id = compose_service_container_id(docker_exe)
        except LauncherError:
            statuses["Database"] = "UNKNOWN"
        else:
            if container_id:
                statuses["Database"] = (
                    "HEALTHY"
                    if database_is_healthy(docker_exe, container_id)
                    else "UNAVAILABLE"
                )
            else:
                statuses["Database"] = "STOPPED"
    return statuses


class EagleVisionLauncher:
    STATUS_NAMES = (
        "Docker Engine",
        "FastAPI Backend",
        "Eagle Vision Admin Frontend",
        "Database",
        "Ollama AI Service",
    )
    GOOD_STATUSES = {"RUNNING", "HEALTHY", "ACCESSIBLE", "AVAILABLE"}

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Eagle Vision AI")
        self.root.geometry("820x620")
        self.root.minsize(720, 560)
        self.root.configure(bg="#101722")
        self.events = queue.Queue()
        self._closed = threading.Event()
        self._busy = False
        self._log_process = None
        self._log_window = None
        self._status_labels = {}
        self._action_buttons = []
        self._build_interface()
        icon_path = PROJECT_ROOT / "launcher" / "eagle_vision.ico"
        if icon_path.is_file():
            self.root.iconbitmap(str(icon_path))
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.root.after(100, self._drain_events)
        self._start_monitor()

    def _build_interface(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "Launcher.TButton",
            font=("Segoe UI", 10, "bold"),
            padding=(12, 12),
            background="#263449",
            foreground="#f2f6fc",
            borderwidth=0,
        )
        style.map(
            "Launcher.TButton",
            background=[("active", "#354761"), ("disabled", "#202a38")],
            foreground=[("disabled", "#78879a")],
        )
        style.configure(
            "Start.TButton",
            background="#16a37a",
            foreground="#ffffff",
        )
        style.map("Start.TButton", background=[("active", "#20bd90")])

        outer = tk.Frame(self.root, bg="#101722", padx=32, pady=26)
        outer.pack(fill="both", expand=True)
        tk.Label(
            outer,
            text="EAGLE VISION AI",
            bg="#101722",
            fg="#f2f6fc",
            font=("Segoe UI", 23, "bold"),
        ).pack(anchor="w")
        tk.Label(
            outer,
            text="ADMIN / INVESTIGATOR DASHBOARD",
            bg="#101722",
            fg="#66d9ef",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", pady=(2, 20))

        actions = tk.Frame(outer, bg="#101722")
        actions.pack(fill="x")
        action_items = (
            ("START EAGLE VISION", "start"),
            ("STOP EAGLE VISION", "stop"),
            ("RESTART EAGLE VISION", "restart"),
            ("OPEN ADMIN DASHBOARD", "open"),
            ("VIEW LIVE LOGS", "logs"),
        )
        for index, (label, action) in enumerate(action_items):
            button = ttk.Button(
                actions,
                text=label,
                style="Start.TButton" if action == "start" else "Launcher.TButton",
                command=lambda selected=action: self._run_action(selected),
            )
            button.grid(
                row=index // 2,
                column=index % 2,
                sticky="ew",
                padx=(0, 10) if index % 2 == 0 else (10, 0),
                pady=6,
            )
            if action != "logs":
                self._action_buttons.append(button)
        actions.columnconfigure(0, weight=1)
        actions.columnconfigure(1, weight=1)

        status_panel = tk.Frame(
            outer,
            bg="#172231",
            padx=20,
            pady=16,
            highlightthickness=1,
            highlightbackground="#263449",
        )
        status_panel.pack(fill="both", expand=True, pady=(20, 12))
        tk.Label(
            status_panel,
            text="SYSTEM MONITORING",
            bg="#172231",
            fg="#f2f6fc",
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", pady=(0, 12))
        for name in self.STATUS_NAMES:
            row = tk.Frame(status_panel, bg="#172231")
            row.pack(fill="x", pady=7)
            tk.Label(
                row,
                text=name,
                bg="#172231",
                fg="#c1ccda",
                font=("Segoe UI", 10),
            ).pack(side="left")
            value = tk.Label(
                row,
                text="CHECKING",
                bg="#172231",
                fg="#f4c95d",
                font=("Segoe UI", 9, "bold"),
            )
            value.pack(side="right")
            self._status_labels[name] = value

        self.message = tk.StringVar(
            value="Ready. Start Eagle Vision to open the local Admin Dashboard."
        )
        tk.Label(
            outer,
            textvariable=self.message,
            bg="#101722",
            fg="#9baabd",
            font=("Segoe UI", 9),
            anchor="w",
            wraplength=740,
        ).pack(fill="x")

    def _start_monitor(self):
        def monitor():
            while not self._closed.is_set():
                try:
                    self.events.put(("statuses", get_monitor_statuses()))
                except LauncherError as error:
                    self.events.put(("message", str(error)))
                self._closed.wait(POLL_INTERVAL_SECONDS)

        threading.Thread(target=monitor, daemon=True).start()

    def _run_action(self, action):
        if action == "logs":
            self._show_live_logs()
            return
        if self._busy:
            return
        self._busy = True
        for button in self._action_buttons:
            button.configure(state="disabled")
        self.message.set("Working...")

        def progress(text):
            self.events.put(("message", text))

        def worker():
            try:
                if action == "start":
                    start_and_open_dashboard(progress)
                elif action == "stop":
                    stop_application(progress)
                elif action == "restart":
                    restart_application(progress)
                    open_admin_dashboard(progress)
                elif action == "open":
                    open_admin_dashboard(progress)
                self.events.put(("finished", None))
            except LauncherError as error:
                self.events.put(("failed", str(error)))

        threading.Thread(target=worker, daemon=True).start()

    def _drain_events(self):
        if self._closed.is_set():
            return
        while True:
            try:
                kind, payload = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "statuses":
                for name, status in payload.items():
                    label = self._status_labels[name]
                    label.configure(
                        text=status,
                        fg="#45d6a5" if status in self.GOOD_STATUSES else "#f4c95d"
                        if status == "UNKNOWN" else "#ff7b83",
                    )
            elif kind == "message":
                self.message.set(payload)
            elif kind in ("finished", "failed"):
                self._busy = False
                for button in self._action_buttons:
                    button.configure(state="normal")
                if kind == "failed":
                    self.message.set("Action failed.")
                    messagebox.showerror("Eagle Vision AI", payload, parent=self.root)
                else:
                    self.message.set("Ready.")
            elif kind == "log_line" and self._log_window:
                self._append_log(payload)
            elif kind == "logs_closed":
                self._log_process = None
                self._append_log("Live log stream ended.")
        self.root.after(100, self._drain_events)

    def _show_live_logs(self):
        if self._log_window and self._log_window.winfo_exists():
            self._log_window.lift()
            return
        docker_exe = find_docker_cli()
        if not docker_exe:
            messagebox.showerror(
                "Eagle Vision AI",
                "Docker CLI was not found.",
                parent=self.root,
            )
            return
        ready, detail = docker_engine_status(docker_exe)
        if not ready:
            messagebox.showerror(
                "Eagle Vision AI",
                "Docker Engine is unavailable. {0}".format(detail),
                parent=self.root,
            )
            return

        window = tk.Toplevel(self.root)
        self._log_window = window
        window.title("Eagle Vision AI - Live Logs")
        window.geometry("820x480")
        window.configure(bg="#101722")
        text = tk.Text(
            window,
            bg="#0b111a",
            fg="#c9d6e5",
            insertbackground="#ffffff",
            font=("Consolas", 9),
            wrap="word",
            state="disabled",
        )
        self._log_text = text
        scrollbar = ttk.Scrollbar(window, command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        text.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)
        scrollbar.pack(side="right", fill="y", padx=(0, 10), pady=10)
        window.protocol("WM_DELETE_WINDOW", self._close_logs)
        try:
            self._log_process = subprocess.Popen(
                compose_command(
                    docker_exe,
                    "logs",
                    "--follow",
                    "--tail",
                    "100",
                    "--no-color",
                ),
                cwd=str(PROJECT_ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=hidden_console_flags(),
            )
        except OSError as error:
            self._close_logs()
            messagebox.showerror(
                "Eagle Vision AI",
                "Could not start the live log stream: {0}".format(error),
                parent=self.root,
            )
            return

        def read_logs(process):
            if process.stdout:
                for line in process.stdout:
                    self.events.put(
                        ("log_line", sanitize_output(line.rstrip("\r\n")))
                    )
                process.wait()
                self.events.put(("logs_closed", None))

        threading.Thread(
            target=read_logs,
            args=(self._log_process,),
            daemon=True,
        ).start()

    def _append_log(self, line):
        if (
            not self._log_window
            or not self._log_window.winfo_exists()
            or not getattr(self, "_log_text", None)
        ):
            return
        text = self._log_text
        text.configure(state="normal")
        text.insert("end", line + "\n")
        text.see("end")
        text.configure(state="disabled")

    def _close_logs(self):
        if self._log_process and self._log_process.poll() is None:
            self._log_process.terminate()
            try:
                self._log_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._log_process.kill()
        self._log_process = None
        if self._log_window and self._log_window.winfo_exists():
            self._log_window.destroy()
        self._log_window = None
        self._log_text = None

    def _close(self):
        self._closed.set()
        self._close_logs()
        self.root.destroy()


def main():
    app = EagleVisionLauncher()
    app.root.mainloop()


if __name__ == "__main__":
    main()
