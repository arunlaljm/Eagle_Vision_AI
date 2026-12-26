import io
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


LAUNCHER_DIR = Path(__file__).resolve().parent
if str(LAUNCHER_DIR) not in sys.path:
    sys.path.insert(0, str(LAUNCHER_DIR))

import vice_banks


class ViceBanksLauncherTests(unittest.TestCase):
    def test_quick_tunnel_targets_only_the_local_vice_banks_root(self):
        process = Mock()
        process.stdout = io.StringIO(
            "Quick Tunnel ready: https://sample-123.trycloudflare.com\n"
        )
        process.poll.return_value = None

        with patch.object(
            vice_banks.subprocess,
            "Popen",
            return_value=process,
        ) as popen, patch.object(
            vice_banks.shared,
            "url_is_accessible",
            side_effect=[False, True],
        ) as url_is_accessible, patch.object(
            vice_banks.time,
            "sleep",
        ):
            result_process, public_url = vice_banks.start_cloudflare_quick_tunnel(
                Path("cloudflared.exe")
            )

        self.assertIs(result_process, process)
        self.assertEqual(public_url, "https://sample-123.trycloudflare.com")
        self.assertEqual(url_is_accessible.call_count, 2)
        self.assertEqual(
            popen.call_args.args[0],
            [
                "cloudflared.exe",
                "tunnel",
                "--protocol",
                "http2",
                "--url",
                "http://127.0.0.1:8000",
            ],
        )
        self.assertEqual(
            popen.call_args.kwargs["creationflags"],
            vice_banks.shared.hidden_console_flags(),
        )

    def test_quick_tunnel_does_not_open_an_unreachable_public_url(self):
        process = Mock()
        process.poll.return_value = None

        with patch.object(
            vice_banks,
            "QUICK_TUNNEL_READY_TIMEOUT_SECONDS",
            1,
        ), patch.object(
            vice_banks.time,
            "monotonic",
            side_effect=[0, 0, 0, 1],
        ), patch.object(
            vice_banks.time,
            "sleep",
        ), patch.object(
            vice_banks.shared,
            "url_is_accessible",
            return_value=False,
        ) as url_is_accessible:
            with self.assertRaisesRegex(
                vice_banks.shared.LauncherError,
                "DNS may not have propagated",
            ):
                vice_banks.wait_for_public_tunnel(
                    process,
                    "https://sample-123.trycloudflare.com",
                )

        url_is_accessible.assert_called_once_with(
            "https://sample-123.trycloudflare.com"
        )

    def test_tunnel_url_is_opened_only_when_the_tunnel_is_running(self):
        process = Mock()
        process.poll.return_value = None
        url = "https://sample-123.trycloudflare.com"
        with patch.object(vice_banks.webbrowser, "open", return_value=True) as opened:
            vice_banks.open_public_url(process, url)

        opened.assert_called_once_with(url, new=2)

    def test_public_url_cannot_open_without_a_live_tunnel(self):
        with patch.object(vice_banks.webbrowser, "open") as opened:
            with self.assertRaises(vice_banks.shared.LauncherError):
                vice_banks.open_public_url(None, "")

        opened.assert_not_called()

    def test_one_click_start_checks_services_before_opening_tunnel_url(self):
        events = []
        process = Mock()
        public_url = "https://sample-123.trycloudflare.com"
        with patch.object(
            vice_banks,
            "find_cloudflared",
            return_value=Path("cloudflared.exe"),
        ), patch.object(
            vice_banks.shared,
            "run_command",
            return_value=subprocess.CompletedProcess(
                ["cloudflared"], 0, "cloudflared version", ""
            ),
        ), patch.object(
            vice_banks,
            "start_shared_services",
            side_effect=lambda progress: events.append("services-ready"),
        ), patch.object(
            vice_banks,
            "start_cloudflare_quick_tunnel",
            side_effect=lambda *args: (
                events.append("tunnel-ready") or (process, public_url)
            ),
        ), patch.object(
            vice_banks,
            "open_public_url",
            side_effect=lambda tunnel, url: events.append("opened:" + url),
        ):
            result = vice_banks.start_vice_banks()

        self.assertEqual(result, (process, public_url))
        self.assertEqual(
            events,
            [
                "services-ready",
                "tunnel-ready",
                "opened:https://sample-123.trycloudflare.com",
            ],
        )

    def test_shared_compose_service_is_reused_when_healthy(self):
        compose_ok = subprocess.CompletedProcess(["docker"], 0, "", "")
        with patch.object(vice_banks.shared, "check_project_files"), patch.object(
            vice_banks.shared,
            "find_docker_cli",
            return_value=Path("docker.exe"),
        ), patch.object(
            vice_banks.shared,
            "find_docker_desktop",
            return_value=None,
        ), patch.object(
            vice_banks.shared,
            "ensure_docker_engine",
        ), patch.object(
            vice_banks.shared,
            "run_command",
            return_value=compose_ok,
        ) as run, patch.object(
            vice_banks.shared,
            "compose_service_is_healthy",
            return_value=True,
        ), patch.object(
            vice_banks.shared,
            "compose_service_has_loopback_binding",
            return_value=True,
        ), patch.object(
            vice_banks.shared,
            "backend_is_healthy",
            return_value=True,
        ), patch.object(
            vice_banks.shared,
            "url_is_accessible",
            return_value=True,
        ), patch.object(
            vice_banks.shared,
            "wait_for_backend",
        ) as wait_backend, patch.object(
            vice_banks,
            "wait_for_vice_banks_frontend",
        ) as wait_frontend:
            docker_exe = vice_banks.start_shared_services()

        self.assertEqual(docker_exe, Path("docker.exe"))
        run.assert_called_once_with(
            ["docker.exe", "compose", "version"],
            timeout=15,
        )
        wait_backend.assert_called_once_with(None)
        wait_frontend.assert_called_once_with(None)

    def test_unhealthy_shared_service_uses_compose_up_without_removing_data(self):
        responses = [
            subprocess.CompletedProcess(["docker"], 0, "", ""),
            subprocess.CompletedProcess(["docker"], 0, "", ""),
        ]
        with patch.object(vice_banks.shared, "check_project_files"), patch.object(
            vice_banks.shared,
            "find_docker_cli",
            return_value=Path("docker.exe"),
        ), patch.object(
            vice_banks.shared,
            "find_docker_desktop",
            return_value=None,
        ), patch.object(
            vice_banks.shared,
            "ensure_docker_engine",
        ), patch.object(
            vice_banks.shared,
            "run_command",
            side_effect=responses,
        ) as run, patch.object(
            vice_banks.shared,
            "compose_service_is_healthy",
            return_value=False,
        ), patch.object(
            vice_banks.shared,
            "wait_for_backend",
        ), patch.object(
            vice_banks,
            "wait_for_vice_banks_frontend",
        ):
            vice_banks.start_shared_services()

        self.assertEqual(
            run.call_args_list[1].args[0],
            [
                "docker.exe",
                "compose",
                "-f",
                str(vice_banks.shared.DEMO_COMPOSE_FILE),
                "up",
                "-d",
                "--build",
            ],
        )
        self.assertNotIn("down", run.call_args_list[1].args[0])

    def test_existing_healthy_service_is_recreated_when_port_is_exposed(self):
        responses = [
            subprocess.CompletedProcess(["docker"], 0, "", ""),
            subprocess.CompletedProcess(["docker"], 0, "", ""),
        ]
        with patch.object(vice_banks.shared, "check_project_files"), patch.object(
            vice_banks.shared,
            "find_docker_cli",
            return_value=Path("docker.exe"),
        ), patch.object(
            vice_banks.shared,
            "find_docker_desktop",
            return_value=None,
        ), patch.object(
            vice_banks.shared,
            "ensure_docker_engine",
        ), patch.object(
            vice_banks.shared,
            "run_command",
            side_effect=responses,
        ) as run, patch.object(
            vice_banks.shared,
            "compose_service_is_healthy",
            return_value=True,
        ), patch.object(
            vice_banks.shared,
            "compose_service_has_loopback_binding",
            return_value=False,
        ), patch.object(
            vice_banks.shared,
            "wait_for_backend",
        ), patch.object(
            vice_banks,
            "wait_for_vice_banks_frontend",
        ):
            vice_banks.start_shared_services()

        self.assertEqual(
            run.call_args_list[1].args[0],
            [
                "docker.exe",
                "compose",
                "-f",
                str(vice_banks.shared.DEMO_COMPOSE_FILE),
                "up",
                "-d",
                "--build",
            ],
        )

    def test_public_link_copy_requires_live_tunnel_and_copies_url(self):
        class Clipboard:
            def __init__(self):
                self.copied = ""

            def clipboard_clear(self):
                self.copied = ""

            def clipboard_append(self, value):
                self.copied += value

            def update(self):
                pass

        process = Mock()
        process.poll.return_value = None
        clipboard = Clipboard()
        url = "https://sample-123.trycloudflare.com"

        vice_banks.copy_public_url(clipboard, process, url)
        self.assertEqual(clipboard.copied, url)

        with self.assertRaises(vice_banks.shared.LauncherError):
            vice_banks.copy_public_url(clipboard, None, url)


if __name__ == "__main__":
    unittest.main()
