# Project Guidelines

## Environment Setup

This project uses `uv` for dependency management and virtual environment handling.

**When executing any task or command:**
- Always run commands within the uv virtual environment context
- Use `uv run` to execute Python scripts and tools
- Use `uv sync` to ensure dependencies are synchronized before major operations
- Do not use bare `python` or `pip` commands—use uv equivalents

**Example workflow:**
```bash
# Sync dependencies
uv sync

# Run main application
uv run python main.py

# Run specific module
uv run python src/module.py
```

## Python Version

- Required: Python >=3.12, <3.14
- See `.python-version` for locked version
- Note: Python 3.13 may have stability issues with `debugpy` + `textual` combination

## Build and Test

- Install dependencies: `uv sync`
- Run application: `uv run python main.py`
- Format code: `uv run ruff format src/`
- Lint code: `uv run ruff check src/`
- Fix lint issues automatically: `uv run ruff check --fix src/`

## Code Style and Linting

This project uses **Ruff** for formatting and linting. Follow the rules configured in `ruff.toml`:

**Key Ruff Configurations:**
- **Target Python version**: 3.12
- **Documentation convention**: Numpy-style docstrings
- **Code style**: All lint rules enabled except:
  - `T201` (print statements)
  - `COM812` (trailing commas)
  - `E501` (line length)
- **Format settings**: Docstring code formatting enabled

**When writing code:**
- Follow Numpy docstring conventions for all functions and classes
- Avoid print statements (use logging instead)
- Write clean, linted code that passes `uv run ruff check`
- Use `uv run ruff format` to auto-format code before committing

## Type Hints

Apply type hints consistently throughout the codebase. This project uses **ty**, an extremely fast Python type checker by Astral.

**Guidelines:**
- Add type hints to all function parameters and return values
- Use type hints for class attributes and module-level variables
- Prefer specific types over generic `Any` when possible
- Use `Optional[T]` for nullable values, `Union[T1, T2]` for multiple types
- Import types from `typing` module (e.g., `List`, `Dict`, `Tuple`) or use built-in generics for Python 3.12+
- Document type information in Numpy-style docstrings alongside type hints

**Type Checking with ty:**
- The ty language server is integrated into VS Code and provides real-time type checking feedback
- Run type checks manually: `uvx ty check` (or `uv run ty check` if added to dependencies)
- ty supports partial type coverage and gradual typing, so you can incrementally add types
- Resolve all ty diagnostic warnings before committing code

**Example:**
```python
from typing import Optional

def process_audio(
    input_path: str,
    output_path: str,
    sample_rate: Optional[int] = None,
) -> bool:
    """Process audio file.

    Parameters
    ----------
    input_path : str
        Path to input audio file.
    output_path : str
        Path to save processed audio.
    sample_rate : Optional[int], default=None
        Target sample rate. If None, use original.

    Returns
    -------
    bool
        True if processing succeeded, False otherwise.
    """
```

## Project Structure

- `src/` — Main application modules
  - `recording.py` — Audio recording functionality
  - `transcription.py` — Speech-to-text via WhisperX
  - `ui.py` — TUI interface (Textual)
- `main.py` — Application entry point
- `pyproject.toml` — Project metadata and dependencies

## Important Notes

- Debug execution must start from `main.py`, not `src/ui.py`
- Windows environment required (system audio loopback feature needed)
- All work on files within this project must use uv virtual environment
