# AKcelerate

AKcelerate is a Django college-project prototype for a college-verified student recruitment platform.

## Features

- Separate Student, College, and Company portal entry, registration, and sign-in pages.
- College email domains require superuser approval before students can register with them.
- Student registration matches the college from the approved email domain and requires email verification.
- Students can maintain their academic profile, skills, qualifications, and experience; verified profile changes return for college review.
- College staff can review only their own students and see which companies selected them.
- Companies can manage opportunities, browse verified student profiles, and mark applications as selected.
- Selected students see an in-app notice on their dashboard after sign-in.
- Django admin is available at `/admin/`.

## Local setup

On Windows PowerShell:

```powershell
py -3.14 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Open the site at `http://127.0.0.1:8000/`. Each portal card opens its portal page, where users can choose to register or sign in. The administrator is at `http://127.0.0.1:8000/admin/`; create an administrator with `python manage.py createsuperuser` if needed. A fresh checkout contains no user accounts or sample selection data.

SQLite is the default and `db.sqlite3` is local data. Run `python manage.py migrate` to apply any pending migrations.

## Local environment

Settings are read from `.env`. Keep secrets and database credentials out of source control. The default email backend is Django's console backend and does not send real mail. Real email delivery requires SMTP configuration.

## Deploy to Render with Neon PostgreSQL

Render's app filesystem is not a reliable place for a production SQLite database. This setup uses Render for the Django app and Neon for persistent PostgreSQL storage.

1. Create a Neon project and copy its pooled PostgreSQL connection string. Keep it private; do not add it to GitHub or paste it into chat.
2. In Render, create a Web Service from the public GitHub repository `AnshumanKhandakiya/AKcelerate`. Choose a Python runtime supported by the pinned Django version in `requirements.txt`.
3. Configure the service commands:

   - Build: `pip install -r requirements.txt && python manage.py collectstatic --noinput`
   - Start: `gunicorn config.wsgi:application`

4. Add these environment variables in Render's service settings. Replace the host with the service's actual `*.onrender.com` hostname, and use a newly generated secret key:

   ```text
   DJANGO_DEBUG=False
   DJANGO_SECRET_KEY=<a-long-random-secret>
   DJANGO_ALLOWED_HOSTS=<your-service>.onrender.com
   DATABASE_URL=<your-private-Neon-pooled-connection-string>
   ```

   The database URL parser requires SSL for PostgreSQL connections. Never commit `.env` or put the Neon URL in source control.

   Student registration requires email verification. Configure SMTP in the same Render environment:

   ```text
   DJANGO_EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
   DJANGO_DEFAULT_FROM_EMAIL=noreply@example.com
   DJANGO_EMAIL_HOST=<SMTP host>
   DJANGO_EMAIL_PORT=587
   DJANGO_EMAIL_USE_TLS=True
   DJANGO_EMAIL_HOST_USER=<SMTP username>
   DJANGO_EMAIL_HOST_PASSWORD=<SMTP password>
   ```

   Do not use the console email backend for the deployed app. The application will reject student registration rather than create an account whose verification email cannot be delivered.

5. Apply migrations and create the administrator using a Render Shell, or from a local checkout whose private `.env` contains the same `DATABASE_URL`:

   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   ```

The project serves Django static files through WhiteNoise. Neon owns the persistent database; back it up using Neon. The default local setup still uses SQLite when `DATABASE_URL` is unset.

## Checks

Run:

```powershell
python manage.py test
python manage.py check
python manage.py makemigrations --check --dry-run
```
