PY ?= .venv/bin/python
.PHONY: setup migrate seed demo test test-postgres run admin clean

setup:
	python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

migrate:
	$(PY) manage.py migrate

seed:
	$(PY) manage.py seed_demo

# Create the database, load synthetic demo data (first time)
demo: migrate seed

test:
	$(PY) -m pytest -q

# Same tests against a local PostgreSQL (see README for the variables)
test-postgres:
	POSTGRES_DB=$${POSTGRES_DB:-labdb} $(PY) -m pytest -q

run:
	$(PY) manage.py runserver

admin:
	$(PY) manage.py createsuperuser

clean:
	rm -rf db.sqlite3 .pytest_cache staticfiles
