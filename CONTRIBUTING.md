# Contributing to Large Context Handling System

Thank you for your interest in contributing to the Large Context Handling System! This document provides guidelines and information for contributors.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Setup](#development-setup)
- [Contributing Guidelines](#contributing-guidelines)
- [Pull Request Process](#pull-request-process)
- [Coding Standards](#coding-standards)
- [Testing](#testing)
- [Documentation](#documentation)

## Code of Conduct

This project adheres to a code of conduct that we expect all contributors to follow. Please be respectful and constructive in all interactions.

## Getting Started

1. Fork the repository on GitHub
2. Clone your fork locally
3. Set up the development environment
4. Create a new branch for your feature or bug fix
5. Make your changes
6. Test your changes
7. Submit a pull request

## Development Setup

### Prerequisites

- Python 3.8 or higher
- Git
- Virtual environment tool (venv, conda, etc.)

### Setup Steps

```bash
# Clone your fork
git clone https://github.com/your-username/large-context-handling.git
cd large-context-handling

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install development dependencies
pip install -r requirements.txt
pip install -e ".[dev]"

# Set up pre-commit hooks
pre-commit install

# Copy environment template
cp .env.example .env
# Edit .env with your API keys for testing
```

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src --cov-report=html

# Run specific test file
pytest tests/test_context_manager.py

# Run tests with specific markers
pytest -m "not slow"
```

### Code Quality Checks

```bash
# Format code with black
black src/ tests/ demo/

# Check code style with flake8
flake8 src/ tests/ demo/

# Type checking with mypy
mypy src/

# Run all quality checks
pre-commit run --all-files
```

## Contributing Guidelines

### Types of Contributions

We welcome several types of contributions:

- **Bug Reports**: Report bugs using GitHub issues
- **Feature Requests**: Suggest new features or improvements
- **Code Contributions**: Submit bug fixes or new features
- **Documentation**: Improve or add documentation
- **Tests**: Add or improve test coverage

### Bug Reports

When reporting bugs, please include:

- Clear description of the issue
- Steps to reproduce the problem
- Expected vs. actual behavior
- Environment details (Python version, OS, etc.)
- Relevant error messages or logs

### Feature Requests

For feature requests, please provide:

- Clear description of the proposed feature
- Use case and motivation
- Possible implementation approach
- Any relevant examples or references

## Pull Request Process

1. **Create a Branch**: Create a feature branch from `main`
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Make Changes**: Implement your changes following our coding standards

3. **Add Tests**: Add tests for new functionality or bug fixes

4. **Update Documentation**: Update relevant documentation

5. **Run Tests**: Ensure all tests pass
   ```bash
   pytest
   pre-commit run --all-files
   ```

6. **Commit Changes**: Use clear, descriptive commit messages
   ```bash
   git commit -m "feat: add semantic context compression feature"
   ```

7. **Push Changes**: Push to your fork
   ```bash
   git push origin feature/your-feature-name
   ```

8. **Create Pull Request**: Submit a pull request with:
   - Clear title and description
   - Reference to related issues
   - Summary of changes made
   - Testing information

### Pull Request Requirements

- All tests must pass
- Code coverage should not decrease
- Code must follow our style guidelines
- Documentation must be updated if applicable
- Commit messages should follow conventional commit format

## Coding Standards

### Python Style Guide

We follow PEP 8 with some modifications:

- Line length: 88 characters (Black default)
- Use type hints for all public functions
- Use docstrings for all public classes and functions
- Follow Google-style docstrings

### Code Organization

```python
"""
Module docstring describing the module's purpose.
"""

import standard_library
import third_party_library

from . import local_module


class ExampleClass:
    """Class docstring describing the class."""
    
    def __init__(self, param: str) -> None:
        """Initialize the class.
        
        Args:
            param: Description of the parameter.
        """
        self.param = param
    
    def public_method(self, arg: int) -> str:
        """Public method with clear docstring.
        
        Args:
            arg: Description of the argument.
            
        Returns:
            Description of the return value.
            
        Raises:
            ValueError: When arg is invalid.
        """
        return str(arg)
    
    def _private_method(self) -> None:
        """Private method for internal use."""
        pass
```

### Commit Message Format

We use conventional commits:

```
type(scope): description

[optional body]

[optional footer]
```

Types:
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `style`: Code style changes
- `refactor`: Code refactoring
- `test`: Adding or updating tests
- `chore`: Maintenance tasks

Examples:
```
feat(context): add semantic compression algorithm
fix(memory): resolve memory leak in cleanup process
docs(readme): update installation instructions
```

## Testing

### Test Structure

```
tests/
├── __init__.py
├── test_context_manager.py
├── test_memory_system.py
├── test_agent_system.py
├── test_tool_manager.py
├── test_multi_agent_system.py
└── integration/
    ├── __init__.py
    └── test_full_workflow.py
```

### Writing Tests

- Use descriptive test names
- Follow AAA pattern (Arrange, Act, Assert)
- Use fixtures for common setup
- Mock external dependencies
- Test both success and failure cases

```python
def test_context_compression_preserves_important_messages():
    """Test that context compression preserves high-importance messages."""
    # Arrange
    context_manager = ContextManager(max_tokens=100)
    context_manager.add_message("user", "Important question")
    context_manager.add_message("assistant", "Detailed response")
    
    # Act
    compressed_window = context_manager.get_context_window()
    
    # Assert
    assert len(compressed_window.messages) > 0
    assert "Important question" in str(compressed_window.messages)
```

### Test Categories

- **Unit Tests**: Test individual components in isolation
- **Integration Tests**: Test component interactions
- **End-to-End Tests**: Test complete workflows
- **Performance Tests**: Test system performance

## Documentation

### Types of Documentation

1. **Code Documentation**: Docstrings and inline comments
2. **API Documentation**: Generated from docstrings
3. **User Documentation**: README, tutorials, examples
4. **Developer Documentation**: Architecture, contributing guides

### Documentation Standards

- Use clear, concise language
- Include examples where helpful
- Keep documentation up-to-date with code changes
- Use proper Markdown formatting

### Building Documentation

```bash
# Install documentation dependencies
pip install -e ".[docs]"

# Build documentation
cd docs
make html

# View documentation
open _build/html/index.html
```

## Release Process

1. Update version numbers
2. Update CHANGELOG.md
3. Create release branch
4. Run full test suite
5. Create GitHub release
6. Deploy to PyPI (maintainers only)

## Getting Help

- **GitHub Issues**: For bug reports and feature requests
- **Discussions**: For questions and general discussion
- **Email**: For security issues or private matters

## Recognition

Contributors will be recognized in:
- CONTRIBUTORS.md file
- Release notes
- GitHub contributors page

Thank you for contributing to the Large Context Handling System!