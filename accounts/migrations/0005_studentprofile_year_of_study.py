from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0004_studentprofile_experience'),
    ]

    operations = [
        migrations.AddField(
            model_name='studentprofile',
            name='year_of_study',
            field=models.CharField(blank=True, default='', max_length=50),
            preserve_default=False,
        ),
    ]
