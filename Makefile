.PHONY: help install install-dev test test-cov lint format clean run dev

# Default target
help:
	@echo "SnapFlow API - Available commands:"
	@echo ""
	@echo "install      Install production dependencies"
	@echo "install-dev  Install development dependencies"
	@echo "test         Run tests"
	@echo "test-cov     Run tests with coverage"
	@echo "lint         Run linting"
	@echo "format       Format code"
	@echo "clean        Clean up temporary files"
	@echo "run          Run the application"
	@echo "dev          Run the application in development mode"

# Install dependencies
install:
	@echo "Installing production dependencies..."
	pip install -e .

install-dev:
	@echo "Installing development dependencies..."
	pip install -e ".[test]"
	pip install pre-commit black isort flake8 mypy

# Testing
test:
	@echo "Running tests..."
	pytest

test-cov:
	@echo "Running tests with coverage..."
	pytest --cov=app --cov-report=term-missing --cov-report=html

# Code quality
lint:
	@echo "Running linting..."
	flake8 app tests
	mypy app

format:
	@echo "Formatting code..."
	black app tests
	isort app tests

# Clean up
clean:
	@echo "Cleaning up..."
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	rm -rf .coverage htmlcov/ .pytest_cache/

# Run the application
run:
	@echo "Running the application..."
	uvicorn app.main:app --host 0.0.0.0 --port 8000

dev:
	@echo "Running the application in development mode..."
	uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Database
db-init:
	@echo "Initializing database..."
	alembic upgrade head

db-migrate:
	@echo "Creating migration..."
	alembic revision --autogenerate -m "$(message)"

db-upgrade:
	@echo "Applying migrations..."
	alembic upgrade head

db-downgrade:
	@echo "Downgrading migrations..."
	alembic downgrade -1

# Docker
docker-build:
	@echo "Building Docker image..."
	docker build -t snapflow-api .

docker-run:
	@echo "Running Docker container..."
	docker run -p 8000:8000 snapflow-api