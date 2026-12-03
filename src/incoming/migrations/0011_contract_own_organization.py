"""Добавляет ссылку на собственную организацию договора."""

from django.db import migrations, models


class Migration(migrations.Migration):
    """Добавляет ссылку на собственную организацию договора."""

    dependencies = [("incoming", "0010_rename_partner_organizations_is_own")]

    operations = [
        migrations.AddField(
            model_name="contract",
            name="own_organization",
            field=models.ForeignKey(
                null=True,
                to="incoming.organizations",
                on_delete=models.PROTECT,
                related_name="own_contracts",
                limit_choices_to={"is_own": True},
                verbose_name="Собственная организация",
            ),
        ),
    ]
