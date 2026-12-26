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

import start as shared
from config import (
    BACKEND_HEALTH_TIMEOUT_SECONDS,
    PROJECT_ROOT,
    POLL_INTERVAL_SECONDS,
)


VICE_BANKS_URL = "http://127.0.0.1:8000/"
TUNNEL_TARGET_URL = "http://127.0.0.1:8000"
QUICK_TUNNEL_TIMEOUT_SECONDS = 90
QUICK_TUNNEL_READY_TIMEOUT_SECONDS = 45
PUBLIC_URL_PATTERN = re.compile(
    r"https://[A-Za-z0-9-]+\.trycloudflare\.com",
    re.IGNORECASE,
)


def find_cloudflared():
    executable = shutil.which("cloudflared") or shutil.which("cloudflared.exe")
    if executable:
        return Path(executable)

    candidates = []
    for base in (
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
    ):
        candidates.extend((
            Path(base) / "cloudflared" / "cloudflared.exe",
            Path(base) / "Cloudflare" / "cloudflared.exe",
        ))
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.extend((
            Path(local_app_data) / "Microsoft" / "WinGet" / "Links" / "cloudflared.exe",
            Path(local_app_data) / "Programs" / "cloudflared" / "cloudflared.exe",
        ))
    candidates.append(
        Path(os.environ.get("ChocolateyInstall", r"C:\ProgramData\chocolatey"))
        / "bin" / "cloudflared.exe"
    )
    return next((path for path in candidates if path.is_file()), None)


def wait_for_vice_banks_frontend(progress=None):
    shared.notify(progress, "Verifying the Vice Banks frontend...")
    deadline = time.monotonic() + BACKEND_HEALTH_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if shared.url_is_accessible(VICE_BANKS_URL):
            shared.notify(progress, "Vice Banks frontend is accessible.")
            return
        time.sleep(min(POLL_INTERVAL_SECONDS, max(0, deadline - time.monotonic())))
    raise shared.LauncherError(
        "The Vice Banks frontend was not accessible at {0}."
        .format(VICE_BANKS_URL)
    )


def start_shared_services(progress=None):
    shared.check_project_files()
    docker_exe = shared.find_docker_cli()
    if not docker_exe:
        raise shared.LauncherError(
            "Docker CLI was not found. Install or repair Docker Desktop, then retry."
        )
    desktop_exe = shared.find_docker_desktop(docker_exe)
    shared.notify(progress, "Checking Docker Desktop and Docker Engine...")
    shared.ensure_docker_engine(docker_exe, desktop_exe, progress)

    compose_check = shared.run_command(
        [str(docker_exe), "compose", "version"],
        timeout=15,
    )
    if compose_check.returncode != 0:
        raise shared.LauncherError(
            "Docker Compose is unavailable. Update Docker Desktop and verify "
            "the Compose v2 plugin."
        )

    if not (
        shared.compose_service_is_healthy(docker_exe)
        and shared.compose_service_has_loopback_binding(docker_exe)
        and shared.backend_is_healthy()
        and shared.url_is_accessible(VICE_BANKS_URL)
    ):
        shared.notify(progress, "Starting the shared Eagle Vision services...")
        result = shared.run_command(
            shared.compose_command(docker_exe, "up", "-d", "--build"),
            timeout=1800,
        )
        if result.returncode != 0:
            raise shared.LauncherError(
                "Docker Compose could not start the shared application. "
                "Check Docker Desktop and the Compose service logs."
            )
    else:
        shared.notify(progress, "Shared application services are already running.")

    shared.wait_for_backend(progress)
    wait_for_vice_banks_frontend(progress)
    return docker_exe


def start_cloudflare_quick_tunnel(
    cloudflared_exe,
    progress=None,
    cancelled=None,
):
    command = [
        str(cloudflared_exe),
        "tunnel",
        "--protocol",
        "http2",
        "--url",
        TUNNEL_TARGET_URL,
    ]
    shared.notify(progress, "Starting a temporary Cloudflare Quick Tunnel...")
    try:
        process = subprocess.Popen(
            command,
            cwd=str(PROJECT_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=shared.hidden_console_flags(),
        )
    except OSError as error:
        raise shared.LauncherError(
            "Cloudflared could not be started: {0}".format(error)
        ) from error

    output = queue.Queue()

    def read_output():
        try:
            if process.stdout:
                for line in process.stdout:
                    output.put(line.rstrip("\r\n"))
        finally:
            output.put(None)

    threading.Thread(target=read_output, daemon=True).start()
    deadline = time.monotonic() + QUICK_TUNNEL_TIMEOUT_SECONDS
    recent_output = []
    try:
        while time.monotonic() < deadline:
            if cancelled and cancelled.is_set():
                raise shared.LauncherError(
                    "Vice Banks startup was cancelled."
                )
            if process.poll() is not None:
                raise shared.LauncherError(
                    "Cloudflared exited before producing a Quick Tunnel URL."
                )
            try:
                line = output.get(timeout=0.25)
            except queue.Empty:
                continue
            if line is None:
                continue
            recent_output.append(line)
            recent_output = recent_output[-5:]
            match = PUBLIC_URL_PATTERN.search(line)
            if match:
                if process.poll() is not None:
                    raise shared.LauncherError(
                        "Cloudflared exited before the Quick Tunnel became ready."
                    )
                public_url = match.group(0).rstrip(".,;)")
                wait_for_public_tunnel(
                    process,
                    public_url,
                    progress,
                    cancelled,
                )
                return process, public_url

        raise shared.LauncherError(
            "Cloudflared did not provide a Quick Tunnel URL within {0} seconds."
            .format(QUICK_TUNNEL_TIMEOUT_SECONDS)
        )
    except shared.LauncherError as error:
        stop_cloudflare_tunnel(process)
        if recent_output:
            detail = "\n".join(
                shared.sanitize_output(item) for item in recent_output
            )
            raise shared.LauncherError("{0}\n{1}".format(error, detail)) from error
        raise


def wait_for_public_tunnel(process, public_url, progress=None, cancelled=None):
    shared.notify(progress, "Waiting for the public Vice Banks URL to become reachable...")
    deadline = time.monotonic() + QUICK_TUNNEL_READY_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if cancelled and cancelled.is_set():
            raise shared.LauncherError("Vice Banks startup was cancelled.")
        if process.poll() is not None:
            raise shared.LauncherError(
                "Cloudflared exited before the public Vice Banks URL became reachable."
            )
        if shared.url_is_accessible(public_url):
            shared.notify(progress, "Cloudflare Quick Tunnel is connected.")
            return
        time.sleep(min(1, max(0, deadline - time.monotonic())))
    raise shared.LauncherError(
        "The public Vice Banks URL did not become reachable within {0} seconds. "
        "Its DNS may not have propagated yet; check your internet connection and "
        "retry."
        .format(QUICK_TUNNEL_READY_TIMEOUT_SECONDS)
    )


def stop_cloudflare_tunnel(process):
    if process is None or process.poll() is not None:
        return
    try:
        process.terminate()
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)
    except OSError as error:
        if process.poll() is None:
            raise shared.LauncherError(
                "Could not stop the Cloudflare Quick Tunnel: {0}".format(error)
            ) from error


def open_public_url(process, public_url):
    if process is None or process.poll() is not None or not public_url:
        raise shared.LauncherError(
            "The Cloudflare Quick Tunnel is not connected. Start Vice Banks first."
        )
    try:
        opened = webbrowser.open(public_url, new=2)
    except webbrowser.Error as error:
        raise shared.LauncherError(
            "Could not open the Vice Banks public URL: {0}".format(error)
        ) from error
    if not opened:
        raise shared.LauncherError(
            "Windows could not open the Vice Banks public URL in a browser."
        )


def copy_public_url(root, process, public_url):
    if process is None or process.poll() is not None or not public_url:
        raise shared.LauncherError(
            "The Cloudflare Quick Tunnel is not connected. Start Vice Banks first."
        )
    try:
        root.clipboard_clear()
        root.clipboard_append(public_url)
        root.update()
    except tk.TclError as error:
        raise shared.LauncherError(
            "Could not copy the public URL to the clipboard: {0}".format(error)
        ) from error


def start_vice_banks(progress=None, cancelled=None):
    cloudflared = find_cloudflared()
    if not cloudflared:
        raise shared.LauncherError(
            "cloudflared was not found. Install Cloudflare Tunnel and retry."
        )
    version = shared.run_command(
        [str(cloudflared), "--version"],
        timeout=15,
    )
    if version.returncode != 0:
        raise shared.LauncherError("cloudflared was found but could not run.")

    start_shared_services(progress)
    if cancelled and cancelled.is_set():
        raise shared.LauncherError("Vice Banks startup was cancelled.")
    process, public_url = start_cloudflare_quick_tunnel(
        cloudflared,
        progress,
        cancelled,
    )
    try:
        if cancelled and cancelled.is_set():
            raise shared.LauncherError("Vice Banks startup was cancelled.")
        open_public_url(process, public_url)
    except shared.LauncherError:
        stop_cloudflare_tunnel(process)
        raise
    return process, public_url


def get_monitor_statuses(tunnel_process):
    docker_exe = shared.find_docker_cli()
    engine_ready = False
    if docker_exe:
        engine_ready, _detail = shared.docker_engine_status(docker_exe)
    tunnel_connected = (
        tunnel_process is not None and tunnel_process.poll() is None
    )
    return {
        "Docker Engine": "RUNNING" if engine_ready else "UNAVAILABLE",
        "FastAPI Backend": (
            "HEALTHY" if shared.backend_is_healthy() else "UNAVAILABLE"
        ),
        "Vice Banks Frontend": (
            "ACCESSIBLE"
            if shared.url_is_accessible(VICE_BANKS_URL) else "UNAVAILABLE"
        ),
        "Cloudflare Quick Tunnel": (
            "CONNECTED" if tunnel_connected else "DISCONNECTED"
        ),
    }


class ViceBanksLauncher:
    STATUS_NAMES = (
        "Docker Engine",
        "FastAPI Backend",
        "Vice Banks Frontend",
        "Cloudflare Quick Tunnel",
    )
    GOOD_STATUSES = {"RUNNING", "HEALTHY", "ACCESSIBLE", "CONNECTED"}

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Vice Banks Launcher")
        self.root.geometry("760x570")
        self.root.minsize(680, 520)
        self.root.configure(bg="#101722")
        self.events = queue.Queue()
        self._closed = threading.Event()
        self._busy = False
        self._tunnel_process = None
        self._public_url = ""
        self._status_labels = {}
        self._action_buttons = []
        self._build_interface()
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.root.after(100, self._drain_events)
        self._start_monitor()

    def _build_interface(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "Vice.TButton",
            font=("Segoe UI", 10, "bold"),
            padding=(12, 12),
            background="#263449",
            foreground="#f2f6fc",
            borderwidth=0,
        )
        style.map(
            "Vice.TButton",
            background=[("active", "#354761"), ("disabled", "#202a38")],
            foreground=[("disabled", "#78879a")],
        )
        style.configure("ViceStart.TButton", background="#16a37a")
        style.map("ViceStart.TButton", background=[("active", "#20bd90")])

        outer = tk.Frame(self.root, bg="#101722", padx=30, pady=25)
        outer.pack(fill="both", expand=True)
        tk.Label(
            outer,
            text="VICE BANKS",
            bg="#101722",
            fg="#f2f6fc",
            font=("Segoe UI", 23, "bold"),
        ).pack(anchor="w")
        tk.Label(
            outer,
            text="SEPARATE QUICK TUNNEL LAUNCHER",
            bg="#101722",
            fg="#66d9ef",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", pady=(2, 14))
        tk.Label(
            outer,
            text="Quick Tunnel links are temporary and public to anyone who has the URL.",
            bg="#101722",
            fg="#f4c95d",
            font=("Segoe UI", 9),
            wraplength=680,
            anchor="w",
        ).pack(fill="x", pady=(0, 12))

        actions = tk.Frame(outer, bg="#101722")
        actions.pack(fill="x")
        for index, (label, action) in enumerate((
            ("START VICE BANKS", "start"),
            ("STOP VICE BANKS", "stop"),
            ("OPEN PUBLIC URL", "open"),
            ("COPY LINK", "copy"),
        )):
            button = ttk.Button(
                actions,
                text=label,
                style="ViceStart.TButton" if action == "start" else "Vice.TButton",
                command=lambda selected=action: self._run_action(selected),
            )
            button.grid(
                row=0,
                column=index,
                sticky="ew",
                padx=(0, 8) if index == 0 else (8, 0),
            )
            self._action_buttons.append(button)
            actions.columnconfigure(index, weight=1)

        status_panel = tk.Frame(
            outer,
            bg="#172231",
            padx=18,
            pady=15,
            highlightthickness=1,
            highlightbackground="#263449",
        )
        status_panel.pack(fill="both", expand=True, pady=(18, 12))
        tk.Label(
            status_panel,
            text="SERVICE STATUS",
            bg="#172231",
            fg="#f2f6fc",
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", pady=(0, 10))
        for name in self.STATUS_NAMES:
            row = tk.Frame(status_panel, bg="#172231")
            row.pack(fill="x", pady=6)
            tk.Label(
                row,
                text=name,
                bg="#172231",
                fg="#c1ccda",
                font=("Segoe UI", 10),
            ).pack(side="left")
            label = tk.Label(
                row,
                text="CHECKING",
                bg="#172231",
                fg="#f4c95d",
                font=("Segoe UI", 9, "bold"),
            )
            label.pack(side="right")
            self._status_labels[name] = label

        tk.Label(
            status_panel,
            text="Temporary public URL",
            bg="#172231",
            fg="#c1ccda",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(14, 4))
        self.url = tk.StringVar(value="Not connected")
        ttk.Entry(
            status_panel,
            textvariable=self.url,
            font=("Segoe UI", 10),
            state="readonly",
        ).pack(fill="x")
        self.message = tk.StringVar(value="Ready to start Vice Banks.")
        tk.Label(
            outer,
            textvariable=self.message,
            bg="#101722",
            fg="#9baabd",
            font=("Segoe UI", 9),
            anchor="w",
            wraplength=690,
        ).pack(fill="x")

    def _start_monitor(self):
        def monitor():
            while not self._closed.is_set():
                try:
                    self.events.put((
                        "statuses",
                        get_monitor_statuses(self._tunnel_process),
                    ))
                except shared.LauncherError as error:
                    self.events.put(("message", str(error)))
                self._closed.wait(POLL_INTERVAL_SECONDS)

        threading.Thread(target=monitor, daemon=True).start()

    def _run_action(self, action):
        if self._busy:
            return
        if action == "stop" and not self._tunnel_process:
            self.message.set("No Quick Tunnel is running.")
            return
        if action in ("open", "copy"):
            try:
                if action == "open":
                    open_public_url(self._tunnel_process, self._public_url)
                else:
                    copy_public_url(
                        self.root,
                        self._tunnel_process,
                        self._public_url,
                    )
                    self.message.set(
                        "Public link copied. Share it with your other devices."
                    )
            except shared.LauncherError as error:
                messagebox.showerror("Vice Banks Launcher", str(error), parent=self.root)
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
                    if self._tunnel_process and self._tunnel_process.poll() is None:
                        raise shared.LauncherError(
                            "The Cloudflare Quick Tunnel is already running."
                        )
                    process, public_url = start_vice_banks(
                        progress,
                        self._closed,
                    )
                    self._tunnel_process = process
                    self._public_url = public_url
                    if self._closed.is_set():
                        stop_cloudflare_tunnel(process)
                        return
                    self.events.put(("url", public_url))
                else:
                    stop_cloudflare_tunnel(self._tunnel_process)
                    self._tunnel_process = None
                    self._public_url = ""
                    self.events.put(("url", ""))
                    self.events.put((
                        "message",
                        "Quick Tunnel stopped. Shared Docker services remain running.",
                    ))
                self.events.put(("finished", None))
            except shared.LauncherError as error:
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
                        fg="#45d6a5" if status in self.GOOD_STATUSES
                        else "#ff7b83",
                    )
            elif kind == "message":
                self.message.set(payload)
            elif kind == "url":
                self.url.set(payload or "Not connected")
            elif kind in ("finished", "failed"):
                self._busy = False
                for button in self._action_buttons:
                    button.configure(state="normal")
                if kind == "failed":
                    self.message.set("Action failed.")
                    messagebox.showerror(
                        "Vice Banks Launcher",
                        payload,
                        parent=self.root,
                    )
                elif not self.message.get().startswith("Quick Tunnel stopped"):
                    self.message.set("Ready.")
        self.root.after(100, self._drain_events)

    def _close(self):
        self._closed.set()
        try:
            stop_cloudflare_tunnel(self._tunnel_process)
        except shared.LauncherError as error:
            messagebox.showerror("Vice Banks Launcher", str(error), parent=self.root)
        finally:
            self.root.destroy()


def main():
    app = ViceBanksLauncher()
    app.root.mainloop()


if __name__ == "__main__":
    main()
