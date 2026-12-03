"""Назначает существующим договорам организацию, выбранную для этой базы."""

import os

from django.apps.registry import Apps
from django.db import migrations
from django.db.backends.base.schema import BaseDatabaseSchemaEditor


def fill_own_organization(apps: Apps, schema_editor: BaseDatabaseSchemaEditor) -> None:
    """Заполняет пустые ссылки и помечает выбранную организацию собственной."""
    database = schema_editor.connection.alias
    contracts = apps.get_model("incoming", "Contract").objects.using(database).filter(
        own_organization_id__isnull=True
    )
    if not contracts.exists():
        return

    organization_id = os.environ.get("LEGACY_CONTRACT_ORGANIZATION_ID", "").strip()
    if not organization_id.isascii() or not organization_id.isdecimal():
        raise RuntimeError(
            "Укажите ID организации для существующих договоров "
            "в LEGACY_CONTRACT_ORGANIZATION_ID и повторите миграцию."
        )
    organizations = apps.get_model("incoming", "Organizations").objects.using(database)
    if not organizations.filter(pk=int(organization_id)).update(is_own=True):
        raise RuntimeError(f"Организация с ID {organization_id} отсутствует в этой базе.")
    contracts.update(own_organization_id=int(organization_id))


class Migration(migrations.Migration):
    """Привязывает договоры к собственной организации в одной транзакции."""

    dependencies = [("incoming", "0011_contract_own_organization")]

    operations = [
        migrations.RunPython(fill_own_organization, migrations.RunPython.noop),
    ]
