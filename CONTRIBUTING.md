# Contributing to OctoPlan

Thank you for your interest in contributing to OctoPlan! This document provides guidelines and information for contributors.

## Development Setup

1. **Fork and Clone**
   ```bash
   git clone https://github.com/yourusername/octoplan.git
   cd octoplan
   ```

2. **Set up Environment**
   ```bash
   ./scripts/setup.sh
   ```

3. **Install Dependencies**
   ```bash
   uv sync
   ```

## Development Workflow

### 1. Create a Feature Branch
```bash
git checkout -b feature/your-feature-name
```

### 2. Make Changes
- Follow the existing code style and patterns
- Write tests for new functionality
- Update documentation as needed

### 3. Run Tests
```bash
# Run all tests
uv run pytest

# Run specific tests
uv run pytest tests/your_test_file.py

# Run with coverage
uv run pytest --cov=app
```

### 4. Code Quality Checks
```bash
# Type checking
uv run mypy app/

# Linting
uv run ruff check app/

# Formatting
uv run ruff format app/
```

### 5. Commit Changes
```bash
git add .
git commit -m "feat: add your feature description"
```

### 6. Push and Create PR
```bash
git push origin feature/your-feature-name
```

## Code Standards

### Python Style
- Follow PEP 8 guidelines
- Use type hints throughout
- Maximum line length: 120 characters
- Use descriptive variable and function names

### Architecture Patterns
- **Dependency Injection**: Use the DI container for all services
- **Repository Pattern**: Data access through repository interfaces
- **Service Layer**: Business logic in service classes
- **Clean Architecture**: Separate concerns between layers

### Testing
- Write tests for all new functionality
- Aim for >80% test coverage
- Use descriptive test names
- Test both happy path and error cases

### Documentation
- Write clear docstrings for all public methods
- Update README.md for new features
- Add feature documentation in `docs/features/`

## Project Structure

```
app/
├── main.py                 # Application entry point
├── core/                   # Business logic & domain models
│   ├── application.py      # Application factory
│   ├── di_container.py     # Dependency injection
│   └── {domain}/           # Domain-specific modules
├── api/                    # External integrations
├── connections/            # Infrastructure connections
└── utils/                  # Shared utilities
```

## Commit Message Format

Use conventional commits:
- `feat:` - New features
- `fix:` - Bug fixes
- `docs:` - Documentation changes
- `test:` - Test additions/changes
- `refactor:` - Code refactoring
- `chore:` - Maintenance tasks

## Pull Request Guidelines

1. **Title**: Clear, descriptive title
2. **Description**: Explain what and why
3. **Tests**: Include relevant tests
4. **Documentation**: Update docs if needed
5. **Breaking Changes**: Clearly mark any breaking changes

## Getting Help

- Open an issue for bugs or feature requests
- Join discussions in existing issues
- Ask questions in pull request comments

## Code of Conduct

- Be respectful and inclusive
- Focus on constructive feedback
- Help others learn and grow
- Maintain a professional tone

Thank you for contributing to OctoPlan! 🚀
