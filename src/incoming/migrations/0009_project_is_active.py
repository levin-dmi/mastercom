"""Добавляет признак активности проекта."""

from django.db import migrations, models


class Migration(migrations.Migration):
    """Отмечает существующие проекты активными при добавлении поля."""

    dependencies = [
        ("incoming", "0008_partner"),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="is_active",
            field=models.BooleanField(default=True, verbose_name="Активный"),
        ),
    ]
