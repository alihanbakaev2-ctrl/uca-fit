from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        (
            "accounts",
            "0003_remove_profile_year_of_study_remove_user_role_and_more",
        ),
    ]

    operations = [
        migrations.AddField(
            model_name="profile",
            name="privacy_accepted_at",
            field=models.DateTimeField(
                blank=True,
                null=True,
                verbose_name="privacy notice accepted at",
            ),
        ),
    ]
