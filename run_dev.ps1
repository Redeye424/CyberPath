# Windows PowerShell: set up and start CyberPath for local development on port 8001.
# (Streak normally runs on 8000.)  Usage:  .\run_dev.ps1
$env:DJANGO_DEBUG = "1"
$env:CYBERPATH_ALLOW_PRIVATE_WEBHOOKS = "1"   # lets sharing talk to http://localhost:8000 (dev only)
python manage.py migrate
python manage.py runserver 8001
