run_dev:
  python manage.py runserver
  celery -A payment_hook_ingest worker -l info

run_docker:
  docker compose up --build -d && docker compose logs -f

test:
  python manage.py test

migrate_local:
  python manage.py migrate
