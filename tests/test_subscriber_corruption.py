"""Malformed address books must survive attempted updates byte-for-byte."""

import pytest

from src.storage.manager import ConfigError, StorageManager


@pytest.mark.parametrize("content", ['[', '{}', 'null', '"person"', '["a@example.org", 0]'])
@pytest.mark.parametrize("operation", ["add_subscriber", "remove_subscriber"])
def test_subscriber_updates_do_not_replace_corrupt_lists(tmp_path, content, operation):
    store = StorageManager(str(tmp_path))
    path = tmp_path / "subscribers.json"
    path.write_text(content)
    with pytest.raises(ConfigError):
        getattr(store, operation)("a@example.org")
    assert path.read_text() == content


def test_missing_subscriber_file_starts_an_empty_list(tmp_path):
    store = StorageManager(str(tmp_path))
    assert store.load_subscribers() == []
    store.add_subscriber("reader@example.org")
    store.add_subscriber("reader@example.org")
    assert store.load_subscribers() == ["reader@example.org"]
    store.remove_subscriber("reader@example.org")
    assert store.load_subscribers() == []


def test_invalid_utf8_subscribers_are_preserved(tmp_path):
    path = tmp_path / "subscribers.json"
    payload = b'["bad\xff@example.org"]'
    path.write_bytes(payload)
    with pytest.raises(ConfigError):
        StorageManager(str(tmp_path)).add_subscriber("new@example.org")
    assert path.read_bytes() == payload
