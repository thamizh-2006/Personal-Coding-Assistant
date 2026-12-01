from pathlib import Path
from tempfile import TemporaryDirectory

from app.verify.sandbox import detect_test_command


def test_detect_pytest_command():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "pyproject.toml").write_text("[tool.pytest.ini_options]\n", encoding="utf-8")
        assert detect_test_command(root) == ["python", "-m", "pytest", "-q"]


def test_detect_npm_test_command():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "package.json").write_text(
            '{"scripts":{"test":"node --test"}}',
            encoding="utf-8",
        )
        assert detect_test_command(root) == ["npm", "test"]
