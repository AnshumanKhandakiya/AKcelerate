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

## Deploy to PythonAnywhere

PythonAnywhere is the simplest deployment path for this project with SQLite because the app and database can live together in your persistent home directory.

1. Create a PythonAnywhere account and a new web app. Choose a Python version supported by both PythonAnywhere and the pinned Django version in `requirements.txt`.
2. Clone this repository into `/home/<your-username>/AKcelerate` using a Bash console. Create and activate a virtual environment, then install dependencies:

   ```bash
   cd /home/<your-username>/AKcelerate
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Create a `.env` file in the project directory (never commit it) with production values:

   ```dotenv
   DJANGO_SECRET_KEY=<a-long-random-secret>
   DJANGO_DEBUG=False
   DJANGO_ALLOWED_HOSTS=<your-username>.pythonanywhere.com
   DJANGO_DB_ENGINE=django.db.backends.sqlite3
   DJANGO_DB_NAME=/home/<your-username>/AKcelerate/db.sqlite3
   ```

   Use a newly generated secret key and replace both occurrences of `<your-username>`.

4. In the PythonAnywhere Web tab, set the virtualenv path to `/home/<your-username>/AKcelerate/.venv`. Edit the app's WSGI configuration file so it adds the project directory to `sys.path` and loads `config.wsgi.application`:

   ```python
   import sys

   project_home = '/home/<your-username>/AKcelerate'
   if project_home not in sys.path:
       sys.path.insert(0, project_home)

   from config.wsgi import application
   ```

5. In a Bash console with the virtual environment active, initialize the database and static files, then create the administrator:

   ```bash
   cd /home/<your-username>/AKcelerate
   python manage.py migrate
   python manage.py collectstatic --noinput
   python manage.py createsuperuser
   ```

6. In the Web tab, map the URL `/static/` to `/home/<your-username>/AKcelerate/staticfiles`, then reload the web app.

The SQLite database remains in the persistent home directory. Back it up regularly. For a larger or multi-instance deployment, use a managed database instead of SQLite.

## Checks

Run:

```powershell
python manage.py test
python manage.py check
python manage.py makemigrations --check --dry-run
```
