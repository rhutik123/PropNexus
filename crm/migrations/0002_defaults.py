from django.db import migrations

def seed(apps, schema_editor):
    stage = apps.get_model("crm", "Stage")
    for i, name in enumerate(("New lead","Contacted","Qualified","Site visit scheduled","Site visit completed","Negotiation","Booking initiated","Booked","Closed / lost")):
        stage.objects.create(name=name, position=i)
    category = apps.get_model("crm", "Category")
    category.objects.create(name="Utilities", fields={"Consumer number":"text","Units":"number","Amount":"currency"})
    category.objects.create(name="Materials", fields={"Description":"long","Quantity":"number","Rate":"currency"})
    category.objects.create(name="Other")

class Migration(migrations.Migration):
    dependencies = [("crm","0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
