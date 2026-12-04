import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from app.storage import StorageError, delete_pdf, store_pdf


class FailingWriter:
    def __init__(self, file):
        self.file = file

    def __enter__(self):
        self.file.__enter__()
        return self

    def __exit__(self, *args):
        return self.file.__exit__(*args)

    def write(self, data):
        self.file.write(data[:2])
        self.file.flush()
        raise OSError("simulated write failure")


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.storage_root = Path(self.temporary_directory.name)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_store_pdf_returns_relative_uuid_key_and_preserves_contents(self):
        contents = b"%PDF-1.7 sample contents"

        key = store_pdf(contents, self.storage_root)

        self.assertRegex(key, r"^papers/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\.pdf$")
        self.assertFalse(Path(key).is_absolute())
        self.assertEqual((self.storage_root / key).read_bytes(), contents)
        self.assertTrue((self.storage_root / "papers").is_dir())

    def test_store_pdf_generates_unique_keys_without_overwriting(self):
        first = store_pdf(b"first", self.storage_root)
        second = store_pdf(b"second", self.storage_root)

        self.assertNotEqual(first, second)
        self.assertEqual((self.storage_root / first).read_bytes(), b"first")
        self.assertEqual((self.storage_root / second).read_bytes(), b"second")

    def test_delete_pdf_removes_file_and_repeated_delete_succeeds(self):
        key = store_pdf(b"contents", self.storage_root)
        path = self.storage_root / key

        delete_pdf(key, self.storage_root)
        delete_pdf(key, self.storage_root)

        self.assertFalse(path.exists())

    def test_malformed_and_unsafe_keys_are_rejected(self):
        keys = (
            "papers/not-a-uuid.pdf",
            "papers/550E8400-E29B-41D4-A716-446655440000.pdf",
            "papers/550e8400e29b41d4a716446655440000.pdf",
            "papers/550e8400-e29b-41d4-a716-446655440000.txt",
            "other/550e8400-e29b-41d4-a716-446655440000.pdf",
            "papers/nested/550e8400-e29b-41d4-a716-446655440000.pdf",
            "../papers/550e8400-e29b-41d4-a716-446655440000.pdf",
            "papers/../../outside.pdf",
            str(self.storage_root / "papers" / "550e8400-e29b-41d4-a716-446655440000.pdf"),
        )

        for key in keys:
            with self.subTest(key=key):
                with self.assertRaises(StorageError):
                    delete_pdf(key, self.storage_root)

    def test_write_failure_removes_partial_file_and_preserves_cause(self):
        real_open = Path.open

        def open_then_fail(path, *args, **kwargs):
            file = real_open(path, *args, **kwargs)
            if args and args[0] == "xb":
                return FailingWriter(file)
            return file

        with patch.object(Path, "open", open_then_fail):
            with self.assertRaises(StorageError) as raised:
                store_pdf(b"contents", self.storage_root)

        self.assertIsInstance(raised.exception.__cause__, OSError)
        papers = self.storage_root / "papers"
        self.assertEqual(list(papers.iterdir()), [])

    def test_exclusive_creation_failure_never_deletes_preexisting_file(self):
        storage_uuid = uuid.UUID("550e8400-e29b-41d4-a716-446655440000")
        papers = self.storage_root / "papers"
        papers.mkdir()
        existing_file = papers / f"{storage_uuid}.pdf"
        existing_file.write_bytes(b"pre-existing contents")

        with patch("app.storage.uuid.uuid4", return_value=storage_uuid):
            with self.assertRaises(StorageError) as raised:
                store_pdf(b"new contents", self.storage_root)

        self.assertIsInstance(raised.exception.__cause__, FileExistsError)
        self.assertEqual(existing_file.read_bytes(), b"pre-existing contents")

    def test_partial_file_cleanup_failure_preserves_both_errors(self):
        real_open = Path.open

        def open_then_fail(path, *args, **kwargs):
            file = real_open(path, *args, **kwargs)
            if args and args[0] == "xb":
                return FailingWriter(file)
            return file

        def fail_unlink(path, *args, **kwargs):
            raise PermissionError("simulated cleanup failure")

        with (
            patch.object(Path, "open", open_then_fail),
            patch.object(Path, "unlink", fail_unlink),
        ):
            with self.assertRaises(StorageError) as raised:
                store_pdf(b"contents", self.storage_root)

        self.assertIsInstance(raised.exception.write_error, OSError)
        self.assertEqual(str(raised.exception.write_error), "simulated write failure")
        self.assertIsInstance(raised.exception.cleanup_error, PermissionError)
        self.assertEqual(
            str(raised.exception.cleanup_error), "simulated cleanup failure"
        )
        self.assertIs(raised.exception.__cause__, raised.exception.write_error)
        self.assertEqual(len(list((self.storage_root / "papers").iterdir())), 1)

    def test_delete_failure_is_wrapped_with_original_cause(self):
        key = store_pdf(b"contents", self.storage_root)
        real_unlink = Path.unlink

        def fail_target(path, *args, **kwargs):
            if path == self.storage_root / key:
                raise PermissionError("simulated deletion failure")
            return real_unlink(path, *args, **kwargs)

        with patch.object(Path, "unlink", fail_target):
            with self.assertRaises(StorageError) as raised:
                delete_pdf(key, self.storage_root)

        self.assertIsInstance(raised.exception.__cause__, PermissionError)

    def test_papers_directory_symlink_escape_is_rejected_when_supported(self):
        outside = self.storage_root / "outside"
        outside.mkdir()
        papers_link = self.storage_root / "papers"
        try:
            papers_link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks are unavailable on this platform")

        with self.assertRaises(StorageError):
            store_pdf(b"contents", self.storage_root)
        self.assertEqual(list(outside.iterdir()), [])

    def test_pdf_symlink_escape_is_rejected_when_supported(self):
        papers = self.storage_root / "papers"
        papers.mkdir()
        outside = self.storage_root / "outside.pdf"
        outside.write_bytes(b"keep")
        key = f"papers/{uuid.uuid4()}.pdf"
        try:
            (self.storage_root / key).symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("File symlinks are unavailable on this platform")

        with self.assertRaises(StorageError):
            delete_pdf(key, self.storage_root)
        self.assertEqual(outside.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main()
