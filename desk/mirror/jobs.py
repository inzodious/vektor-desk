JOBS = [
    ("0 8,17 * * *", "python -m desk.mirror"),
    {"schedule": "35 23 * * *", "command": "python -m desk.backup --nightly", "title": "Nightly copy"},
]
