import os

os.environ.setdefault("DJANGO_DEBUG", "true")
os.environ.setdefault("DJANGO_SECRET_KEY", "test-secret-key-for-pytest")
os.environ.setdefault("DLQ_CONSOLE_ENCRYPTION_KEY", "test-encryption-key-32-bytes-min")
os.environ.setdefault("DLQ_CONSOLE_ADMIN_PASSWORD", "AdminPassw0rd!")
os.environ.setdefault("DLQ_CONSOLE_REPLAY_RATE_PER_SEC", "1000")
