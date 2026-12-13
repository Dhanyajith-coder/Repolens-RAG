import pytest

from app.config import BACKEND_DIR, settings


@pytest.fixture(autouse=True)
def use_mock_dataset_for_backend_tests(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "data_dir", BACKEND_DIR / "data")
    monkeypatch.setattr(settings, "indexed_repositories_dir", tmp_path / "indexed_repositories")
