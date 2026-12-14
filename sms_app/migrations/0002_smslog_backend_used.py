from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sms_app", "0001_initial"),
    ]

    operations = [
        # Rows that existed before the Strategy refactor were all sent through SMSGate.
        migrations.AddField(
            model_name="smslog",
            name="backend_used",
            field=models.CharField(default="smsgate", max_length=20),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name="smslog",
            name="recipient",
            field=models.CharField(max_length=254),
        ),
    ]
