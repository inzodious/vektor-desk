JOBS = [
    ("20 9,18 * * *", "python -m desk.notify ops"),
    {"name": "email", "title": "Daily brief", "schedule": "50 6 * * 1-5", "command": "python -m desk.notify email", "heavy": False},
    {"name": "morning", "title": "Morning alert", "schedule": "45 6 * * *", "command": "python -m desk.overnight alert", "heavy": False},
]
