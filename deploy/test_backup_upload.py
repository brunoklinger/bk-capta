"""Exercise upload verification and failure handling without AWS credentials/network."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class BackupUploadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "deploy").mkdir()
        shutil.copyfile(Path(__file__).with_name("upload-backup.sh"), self.root / "deploy/upload-backup.sh")
        (self.root / ".env.backup").write_text("BKCAPTA_BACKUP_BUCKET=test-private-backups\nAWS_DEFAULT_REGION=us-east-1\n")
        self.snapshot = self.root / ".backups/test-snapshot"
        self.snapshot.mkdir(parents=True)
        self.remote = self.root / "remote"
        self.remote.mkdir()
        manifest = []
        for name in ("database.dump", "media.tar.gz", "configuration.tar.gz"):
            payload = f"synthetic-only-{name}".encode()
            (self.snapshot / name).write_bytes(payload)
            manifest.append(f"{hashlib.sha256(payload).hexdigest()}  {name}\n")
        (self.snapshot / "SHA256SUMS").write_text("".join(manifest))
        self.bin = self.root / "bin"
        self.bin.mkdir()
        fake = self.bin / "aws"
        fake.write_text("""#!/usr/bin/env python3
import json, os, pathlib, shutil, sys
args = sys.argv[1:]
if args[:2] == ['s3api', 'list-objects-v2']:
    print(json.dumps([int(os.environ.get('TEST_USED', '0'))]))
    sys.exit(0)
assert args[:2] == ['s3', 'cp'], args
source, destination = args[2:4]
remote = pathlib.Path(os.environ['TEST_REMOTE'])
if destination.startswith('s3://'):
    assert '--sse' in args and 'AES256' in args
    shutil.copyfile(source, remote / destination.rsplit('/', 1)[1])
else:
    shutil.copyfile(remote / source.rsplit('/', 1)[1], destination)
    if os.environ.get('TEST_CORRUPT') == '1' and destination.endswith('database.dump'):
        pathlib.Path(destination).write_bytes(b'corrupted-in-transit')
""")
        fake.chmod(0o700)

    def run_upload(self, **extra):
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "TEST_REMOTE": str(self.remote), **extra}
        return subprocess.run(["bash", str(self.root / "deploy/upload-backup.sh"), str(self.snapshot)], env=env, capture_output=True, text=True)

    def test_verified_download_has_completion_marker_and_private_temp_cleanup(self):
        result = self.run_upload()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.remote / "OFFSITE_VERIFIED").is_file())
        self.assertEqual((self.remote / "configuration.tar.gz").read_bytes(), (self.snapshot / "configuration.tar.gz").read_bytes())
        self.assertFalse(list((self.root / ".backups").glob(".offsite-check.*")))

    def test_corrupt_download_fails_without_publishing_completion(self):
        result = self.run_upload(TEST_CORRUPT="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.remote / "OFFSITE_VERIFIED").exists())
        self.assertFalse(list((self.root / ".backups").glob(".offsite-check.*")))

    def test_storage_budget_stops_before_any_upload(self):
        result = self.run_upload(TEST_USED="4500000000")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(self.remote.iterdir()), [])

    def test_incomplete_backup_stops_before_any_upload(self):
        (self.snapshot / "configuration.tar.gz").unlink()
        result = self.run_upload()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(self.remote.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
