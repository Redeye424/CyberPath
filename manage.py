#!/usr/bin/env python
"""Django's command-line utility (runserver, migrate, test, ...)."""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cyberpath.settings")
    # Local convenience: with no secret key configured, treat manage.py as a dev session.
    # (Real servers set DJANGO_SECRET_KEY, so this never switches debug on there.)
    if not os.environ.get("DJANGO_SECRET_KEY") and "DJANGO_DEBUG" not in os.environ:
        os.environ["DJANGO_DEBUG"] = "1"
        if "runserver" in sys.argv:
            os.environ.setdefault("CYBERPATH_ALLOW_PRIVATE_WEBHOOKS", "1")  # lets sharing reach http://localhost
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Install it first:  pip install -r requirements.txt"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
