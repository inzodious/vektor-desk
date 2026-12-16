JOBS = [
    ("0 8,17 * * *", "python -m desk.mirror"),
    {"schedule": "35 23 * * *", "command": "python -m desk.backup --nightly", "title": "Nightly copy"},
    {"name": "prefs", "schedule": "40 6 * * 1-5", "command": "python -m desk.mirror --prefs", "heavy": False, "title": "Escape Vektor ticks"},
    {"name": "prefs-midday", "schedule": "30 12 * * 1-5", "command": "python -m desk.mirror --prefs", "heavy": False, "title": "Escape Vektor ticks"},
]
