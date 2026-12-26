import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


LAUNCHER_DIR = Path(__file__).resolve().parent
if str(LAUNCHER_DIR) not in sys.path:
    sys.path.insert(0, str(LAUNCHER_DIR))

import start


class DockerDiscoveryTests(unittest.TestCase):
    def test_compose_service_loopback_binding_is_verified_from_container(self):
        response = subprocess.CompletedProcess(
            ["docker", "inspect"],
            0,
            '{"8000/tcp":[{"HostIp":"127.0.0.1","HostPort":"8000"}]}',
            "",
        )
        with patch.object(
            start,
            "compose_service_container_id",
            return_value="container-id",
        ), patch.object(start, "run_command", return_value=response) as run:
            self.assertTrue(
                start.compose_service_has_loopback_binding(Path("docker.exe"))
            )

        self.assertEqual(
            run.call_args.args[0],
            [
                "docker.exe",
                "inspect",
                "--format={{json .HostConfig.PortBindings}}",
                "container-id",
            ],
        )

    def test_compose_service_loopback_binding_rejects_all_interface_binding(self):
        response = subprocess.CompletedProcess(
            ["docker", "inspect"],
            0,
            '{"8000/tcp":[{"HostIp":"0.0.0.0","HostPort":"8000"}]}',
            "",
        )
        with patch.object(
            start,
            "compose_service_container_id",
            return_value="container-id",
        ), patch.object(start, "run_command", return_value=response):
            self.assertFalse(
                start.compose_service_has_loopback_binding(Path("docker.exe"))
            )

    def test_run_command_suppresses_windows_console_window(self):
        response = subprocess.CompletedProcess(["docker"], 0, "", "")
        with patch.object(start.subprocess, "run", return_value=response) as run:
            start.run_command(["docker", "info"])

        self.assertEqual(
            run.call_args.kwargs["creationflags"],
            start.hidden_console_flags(),
        )

    def test_process_check_suppresses_windows_console_window(self):
        response = subprocess.CompletedProcess(
            ["tasklist"],
            0,
            '"Docker Desktop.exe","1234","Console","1","123,456 K"',
            "",
        )
        with patch.object(start.subprocess, "run", return_value=response) as run:
            self.assertTrue(start.is_docker_desktop_running())

        self.assertEqual(
            run.call_args.kwargs["creationflags"],
            start.hidden_console_flags(),
        )

    def test_docker_cli_on_path_is_used(self):
        executable = r"C:\Custom Docker\docker.exe"
        with patch.object(start.shutil, "which", return_value=executable):
            self.assertEqual(start.find_docker_cli(), Path(executable))

    def test_docker_cli_is_found_under_registry_install_root(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            install_root = Path(temporary_directory) / "DockerDesktop"
            cli = install_root / "resources" / "bin" / "docker.exe"
            cli.parent.mkdir(parents=True)
            cli.touch()

            with patch.object(start.shutil, "which", return_value=None), patch.object(
                start,
                "_docker_installation_paths",
                return_value=[install_root],
            ):
                self.assertEqual(start.find_docker_cli(), cli)

    def test_desktop_is_found_under_custom_registry_install_root(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            install_root = Path(temporary_directory) / "DockerDesktop"
            desktop = install_root / "Docker Desktop.exe"
            install_root.mkdir()
            desktop.touch()

            with patch.object(
                start,
                "_docker_installation_paths",
                return_value=[install_root],
            ):
                self.assertEqual(start.find_docker_desktop(), desktop)

    def test_registry_install_location_is_included_in_search_paths(self):
        install_root = Path("C:/Custom/DockerDesktop")
        with patch.object(
            start,
            "_registry_install_locations",
            return_value=[install_root],
        ):
            self.assertIn(install_root, start._docker_installation_paths())

    def test_desktop_is_derived_from_custom_cli_install_path(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            install_root = Path(temporary_directory) / "DockerDesktop"
            cli = install_root / "resources" / "bin" / "docker.exe"
            desktop = install_root / "Docker Desktop.exe"
            cli.parent.mkdir(parents=True)
            cli.touch()
            desktop.touch()

            with patch.dict(start.os.environ, {}, clear=True):
                self.assertEqual(start.find_docker_desktop(cli), desktop)

    def test_running_engine_does_not_start_desktop(self):
        with patch.object(start, "docker_engine_status", return_value=(True, "")):
            with patch.object(start, "is_docker_desktop_running") as running:
                with patch.object(start.subprocess, "Popen") as popen:
                    start.ensure_docker_engine(
                        Path("docker.exe"),
                        Path("Docker Desktop.exe"),
                    )

        running.assert_called_once_with()
        popen.assert_not_called()

    def test_unavailable_engine_starts_desktop_and_waits(self):
        with patch.object(
            start,
            "docker_engine_status",
            return_value=(False, "engine starting"),
        ), patch.object(
            start,
            "is_docker_desktop_running",
            return_value=False,
        ), patch.object(
            start.subprocess,
            "Popen",
        ) as popen, patch.object(
            start,
            "wait_for_docker_engine",
        ) as wait_for_engine:
            start.ensure_docker_engine(
                Path("docker.exe"),
                Path("Docker Desktop.exe"),
            )

        popen.assert_called_once()
        self.assertEqual(
            popen.call_args.kwargs["creationflags"],
            start.hidden_console_flags(),
        )
        wait_for_engine.assert_called_once_with(Path("docker.exe"), None)


class DashboardWorkflowTests(unittest.TestCase):
    def test_start_uses_existing_compose_service_and_waits_for_both_urls(self):
        compose_ok = subprocess.CompletedProcess(["docker"], 0, "", "")
        with patch.object(start, "check_project_files"), patch.object(
            start,
            "find_docker_cli",
            return_value=Path("docker.exe"),
        ), patch.object(
            start,
            "find_docker_desktop",
            return_value=Path("Docker Desktop.exe"),
        ), patch.object(start, "ensure_docker_engine"), patch.object(
            start,
            "run_command",
            return_value=compose_ok,
        ) as run, patch.object(
            start,
            "compose_service_is_healthy",
            return_value=True,
        ), patch.object(
            start,
            "backend_is_healthy",
            return_value=True,
        ), patch.object(
            start,
            "frontend_is_accessible",
            return_value=True,
        ), patch.object(start, "wait_for_backend") as wait_backend, patch.object(
            start,
            "wait_for_frontend",
        ) as wait_frontend:
            result = start.start_application()

        self.assertEqual(result, Path("docker.exe"))
        run.assert_called_once_with(
            [str(Path("docker.exe")), "compose", "version"],
            timeout=15,
        )
        wait_backend.assert_called_once_with(None)
        wait_frontend.assert_called_once_with(None)

    def test_start_starts_compose_when_service_is_not_healthy(self):
        responses = [
            subprocess.CompletedProcess(["docker"], 0, "", ""),
            subprocess.CompletedProcess(["docker"], 0, "", ""),
        ]
        with patch.object(start, "check_project_files"), patch.object(
            start,
            "find_docker_cli",
            return_value=Path("docker.exe"),
        ), patch.object(start, "find_docker_desktop", return_value=None), patch.object(
            start,
            "ensure_docker_engine",
        ), patch.object(
            start,
            "run_command",
            side_effect=responses,
        ) as run, patch.object(
            start,
            "compose_service_is_healthy",
            return_value=False,
        ), patch.object(
            start,
            "wait_for_backend",
        ), patch.object(start, "wait_for_frontend"):
            start.start_application()

        self.assertEqual(
            run.call_args_list[1].args[0],
            [
                "docker.exe",
                "compose",
                "-f",
                str(start.DEMO_COMPOSE_FILE),
                "up",
                "-d",
                "--build",
            ],
        )

    def test_open_dashboard_opens_only_the_admin_route(self):
        with patch.object(start, "backend_is_healthy", return_value=True), patch.object(
            start,
            "frontend_is_accessible",
            return_value=True,
        ), patch.object(start.webbrowser, "open", return_value=True) as open_browser:
            start.open_admin_dashboard()

        open_browser.assert_called_once_with(
            "http://localhost:8000/eagle",
            new=2,
        )

    def test_open_dashboard_does_not_open_when_backend_is_unhealthy(self):
        with patch.object(start, "backend_is_healthy", return_value=False), patch.object(
            start.webbrowser,
            "open",
        ) as open_browser:
            with self.assertRaises(start.LauncherError):
                start.open_admin_dashboard()

        open_browser.assert_not_called()

    def test_one_click_start_opens_dashboard_only_after_readiness(self):
        events = []
        with patch.object(
            start,
            "start_application",
            side_effect=lambda progress: events.append("ready"),
        ), patch.object(
            start,
            "open_admin_dashboard",
            side_effect=lambda progress: events.append("opened"),
        ):
            start.start_and_open_dashboard()

        self.assertEqual(events, ["ready", "opened"])

    def test_stop_uses_compose_stop_without_removing_containers_or_data(self):
        with patch.object(
            start,
            "find_docker_cli",
            return_value=Path("docker.exe"),
        ), patch.object(
            start,
            "docker_engine_status",
            return_value=(True, ""),
        ), patch.object(
            start,
            "run_command",
            return_value=subprocess.CompletedProcess(["docker"], 0, "", ""),
        ) as run:
            start.stop_application()

        self.assertEqual(
            run.call_args.args[0],
            [
                "docker.exe",
                "compose",
                "-f",
                str(start.DEMO_COMPOSE_FILE),
                "stop",
            ],
        )


if __name__ == "__main__":
    unittest.main()
