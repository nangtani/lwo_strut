
all:
	@$(MAKE) lint
	@$(MAKE) pytest
        

pytest:
	@export PYTHONPATH=`pwd`
	@pytest

format:
	@black .

lint:
	@pyflakes .
	@ruff check .
	@mypy


default:
	@echo "Hello"
