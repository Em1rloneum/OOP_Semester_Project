"""Start the development server accessible from phones on the same Wi-Fi network.

    python manage.py runphone
    python manage.py runphone --port 8080
"""

from __future__ import annotations

import socket

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand


def _detect_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            ip = probe.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


class Command(BaseCommand):
    help = "Run the development server on 0.0.0.0 so you can open BudgetWise from your phone on the same Wi-Fi."

    def add_arguments(self, parser):
        parser.add_argument(
            "--port",
            type=int,
            default=8000,
            help="Port to listen on (default: 8000).",
        )

    def handle(self, *args, **options):
        port = options["port"]
        lan_ip = _detect_lan_ip()
        if lan_ip not in settings.ALLOWED_HOSTS and "*" not in settings.ALLOWED_HOSTS:
            settings.ALLOWED_HOSTS.append(lan_ip)
        origin = f"http://{lan_ip}:{port}"
        if hasattr(settings, "CSRF_TRUSTED_ORIGINS") and origin not in settings.CSRF_TRUSTED_ORIGINS:
            settings.CSRF_TRUSTED_ORIGINS.append(origin)

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("BudgetWise is ready for your phone (same Wi-Fi):"))
        self.stdout.write(f"  Phone URL : {origin}/")
        self.stdout.write(f"  Local URL : http://127.0.0.1:{port}/")
        self.stdout.write("  Tip       : On your phone browser, choose 'Add to Home Screen' for full-screen app mode.")
        self.stdout.write("")
        call_command("runserver", f"0.0.0.0:{port}")
