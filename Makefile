
all:
	@$(MAKE) lint
	@$(MAKE) pytest
        

pytest:
	@export PYTHONPATH=`pwd`
	@pytest

lint:
	@pyflakes .
	@ruff check .
	@mypy


default:
	@echo "Hello"
