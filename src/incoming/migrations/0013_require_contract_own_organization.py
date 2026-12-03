"""Делает собственную организацию договора обязательной."""

from django.db import migrations, models


class Migration(migrations.Migration):
    """Делает собственную организацию договора обязательной."""

    dependencies = [("incoming", "0012_fill_contract_own_organization")]

    operations = [
        migrations.AlterField(
            model_name="contract",
            name="own_organization",
            field=models.ForeignKey(
                to="incoming.organizations",
                on_delete=models.PROTECT,
                related_name="own_contracts",
                limit_choices_to={"is_own": True},
                verbose_name="Собственная организация",
            ),
        ),
    ]
