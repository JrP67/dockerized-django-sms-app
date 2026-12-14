# SMS Sender: Dockerized Django app with the Strategy pattern

IT 120 final project. A Django web app that sends text messages and keeps a history of
every send in PostgreSQL. The way a message is delivered is chosen at runtime with the
**Strategy design pattern**. The app works for free out of the box (console backend). It
can also deliver by email through Gmail, through your own Android phone (SMSGate), or
through Twilio.

## Features

- **Compose** (`/`): send a message, with a live phone preview, character and segment
  counter, quick templates and Philippine number normalization (`09171234567` becomes
  `+639171234567`). The page shows the active backend.
- **History** (`/history/`): the last 50 messages with search, status filters and a
  `backend_used` column.
- **Detail** (`/history/<id>/`): view one message.
- **Delete** (`/history/<id>/delete/`): delete one message, after a confirmation step.
- **Check status**: ask SMSGate or Twilio for the latest delivery status.
- Every send is saved: recipient, body, status, backend_used, created_at.
- Admin site at `/admin/` (create a user with `docker compose exec web python manage.py createsuperuser`).

## Strategy pattern

All code is in `sms_app/strategies.py`.  

| Role | Class |
|------|-------|
| Strategy interface | `SMSSender`: abstract `send(to, body) -> dict` |
| Concrete strategy | `ConsoleSMSSender`: writes to the container logs, status `sent (simulated)`. **Default.** |
| Concrete strategy | `EmailSender`: sends by email with Django `send_mail` through Gmail SMTP |
| Concrete strategy | `SMSGateSMSSender`: real SMS through your Android phone (the app's original provider) |
| Concrete strategy | `TwilioSMSSender`: real SMS through Twilio (optional, paid) |
| Context / selector | `get_sms_sender()`: reads `SMS_BACKEND` and returns the matching strategy |

`sms_app/views.py` calls only `get_sms_sender().send(to, body)`. The views do not know which
provider is used. To add a provider, write one new `SMSSender` subclass and register it
in `SENDERS`.

If the selected backend is missing a setting, the page shows which setting is missing.
For example, `SMS_BACKEND=twilio` without `TWILIO_ACCOUNT_SID` shows that name. The app
keeps running, and the attempt is saved with status `failed`.

## Prerequisites

- Docker Desktop (Windows/macOS) or Docker Engine (Linux), with Docker Compose v2
- Git

## Quick start

```bash
git clone https://github.com/JrP67/dockerized-django-sms-app.git
cd dockerized-django-sms-app
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
docker compose up --build -d
```

Open http://localhost:8000

What happens on startup:
1. `db` (postgres:16) starts. Its healthcheck runs `pg_isready`.
2. `web` starts only after `db` is healthy.
3. `entrypoint.sh` waits for the database and runs `migrate`.
4. `entrypoint.sh` starts gunicorn on port 8000.

Before you deploy anywhere real, edit `.env`. Set a long random `SECRET_KEY` and a real
`POSTGRES_PASSWORD`. `.env` is listed in `.gitignore`: never commit it.

## Switching the SMS backend

1. Set `SMS_BACKEND` in `.env`.
2. Recreate the web container so it reads the new value:

```bash
docker compose up -d --force-recreate web
```

| `SMS_BACKEND` | Recipient field | Needs in `.env` | Cost |
|---------------|-----------------|-----------------|------|
| `console` (default) | phone number | nothing | free |
| `email` | **email address** | `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | free |
| `smsgate` | phone number | `SMSGATE_USERNAME`, `SMSGATE_PASSWORD` | free (uses your phone's SMS plan) |
| `twilio` | phone number | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER` | paid |

The active backend is shown in the page header and on the Compose page. Each message in
History shows the backend that sent it.

### console (default)

Nothing is really sent. The message is written to the container logs and saved with
status `sent (simulated)`:

```bash
docker compose logs -f web
# web-1  | [ConsoleSMSSender] To: +639171234567 | Body: Hello
```

### email (Gmail)

1. Turn on 2-Step Verification for your Google account.
2. Create an App Password at https://myaccount.google.com/apppasswords.
3. In `.env`, set `EMAIL_HOST_USER` to your Gmail address.
4. Set `EMAIL_HOST_PASSWORD` to the 16-character App Password. Spaces are ignored.
   Do not use your normal Gmail password.
5. Set `SMS_BACKEND=email` and recreate the web container.

The Compose page now asks for an email address instead of a phone number.

### smsgate (Android phone)

1. Install the SMSGate app (https://sms-gate.app) on an Android phone and tap **Online**.
2. Copy the username and password from the app's **Cloud Server** section into
   `SMSGATE_USERNAME` and `SMSGATE_PASSWORD`.
3. Set `SMS_BACKEND=smsgate` and recreate the web container.

### twilio (optional, paid)

Fill in the three `TWILIO_*` values, then set `SMS_BACKEND=twilio`. If any value is
missing, the Compose page names it and nothing is sent.

## Running the tests

```bash
docker compose exec web python manage.py test sms_app
```

## Container lifecycle commands

```bash
docker ps                              # list running containers
docker ps -a                           # include stopped containers
docker compose ps                      # containers of this project only
docker compose logs -f web             # follow the web logs (Ctrl+C to quit)
docker logs final-web-1                # logs of one container by name
docker inspect final-web-1             # full details of a container (JSON)
docker compose stop                    # stop the containers, keep them
docker compose start                   # start the stopped containers again
docker stop final-web-1                # stop one container
docker start final-web-1               # start one container
docker rm final-web-1                  # remove a stopped container
docker compose down                    # stop and remove containers and network; data is kept
docker compose down -v                 # ALSO deletes the pgdata volume: all messages are lost
```

Container names follow `<folder>-<service>-1` (for example `final-web-1`). Run `docker ps` to
see the names on your machine.

## Project layout

```
.
├── Dockerfile               # python:3.12-slim, install deps, collectstatic, gunicorn on :8000
├── entrypoint.sh            # wait for db, migrate, then exec gunicorn
├── docker-compose.yml       # web + db (postgres:16, pgdata volume, pg_isready healthcheck)
├── .env.example             # placeholder settings: copy to .env
├── .dockerignore / .gitignore / .gitattributes
├── requirements.txt
├── manage.py
├── smsproject/              # Django project: settings (all from env vars), urls, wsgi
└── sms_app/
    ├── strategies.py        # Strategy pattern: SMSSender + 4 strategies + get_sms_sender()
    ├── views.py             # compose, history, detail, delete, refresh status
    ├── models.py            # SMSLog (recipient, body, status, backend_used, created_at, ...)
    ├── forms.py             # phone or email recipient, depending on the backend
    ├── phone.py             # phone number normalization to E.164
    ├── context_processors.py# puts the active backend name in every template
    ├── templates/ static/ migrations/ tests.py
```
