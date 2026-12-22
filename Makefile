
all:
	@$(MAKE) lint
	@$(MAKE) pytest
        

pytest:
	@pytest

format:
	@black .

lint:
	@pyflakes .
	@ruff check .
	@mypy


default:
	@echo "Hello"
