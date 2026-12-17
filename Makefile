# 本地开发用 Makefile；Windows 无 make 时请直接用 python manage.py <command>
PY := python

install:
	pip install -r requirements.txt

migrate:
	$(PY) manage.py migrate

migrate-down:
	$(PY) manage.py migrate core zero

dev:
	$(PY) manage.py runserver 0.0.0.0:8080

seed:
	$(PY) manage.py seed --demo

expire:
	$(PY) manage.py expire

test:
	$(PY) manage.py test core

test-contract:
	$(PY) manage.py test core.tests.test_contract core.tests.test_fields

test-perm:
	$(PY) manage.py test core.tests.test_permissions

test-state:
	$(PY) manage.py test core.tests.test_state

.PHONY: install migrate migrate-down dev seed expire test test-contract test-perm test-state
