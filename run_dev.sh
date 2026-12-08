#!/usr/bin/env bash
# macOS/Linux: set up and start CyberPath for local development on port 8001.
export DJANGO_DEBUG=1
export CYBERPATH_ALLOW_PRIVATE_WEBHOOKS=1   # lets sharing talk to http://localhost:8000 (dev only)
python manage.py migrate && python manage.py runserver 8001
