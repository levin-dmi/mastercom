"""Переименовывает таблицу контрагентов и добавляет признак собственной организации."""

from django.db import migrations, models


class Migration(migrations.Migration):
    """Сохраняет организации и их связи с договорами при переименовании."""

    dependencies = [("incoming", "0009_project_is_active")]

    operations = [
        migrations.RenameModel(old_name="Partner", new_name="Organizations"),
        migrations.AddField(
            model_name="organizations",
            name="is_own",
            field=models.BooleanField(default=False, verbose_name="Собственная организация"),
        ),
    ]
