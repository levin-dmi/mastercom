"""Настройки pytest с отдельным экземпляром PostgreSQL."""

import os

from .settings import *

SECRET_KEY = "mastercom-tests-only"
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "postgres",
        "USER": os.environ.get("TEST_DB_USER", "mastercom_test"),
        "PASSWORD": os.environ.get("TEST_DB_PASSWORD", ""),
        "HOST": os.environ.get("TEST_DB_HOST", "127.0.0.1"),
        "PORT": os.environ.get("TEST_DB_PORT", "55433"),
        "TEST": {"NAME": os.environ.get("TEST_DB_NAME", "test_mastercom")},
    },
}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
