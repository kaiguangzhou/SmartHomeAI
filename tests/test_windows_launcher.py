"""Exercise environment selection with simulated Windows installations."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import windows_launcher as win


class LauncherTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "A project with spaces"
        self.root.mkdir()

    def test_supported_windows_cpython(self):
        for version in ("3.10.9", "3.11.8", "3.12.10"):
            self.assertTrue(win.compatible(version, 64, "win-amd64", "cpython"))
        for version in ("3.9.13", "3.13.1", "3.14.0"):
            self.assertFalse(win.compatible(version, 64, "win-amd64", "cpython"))
        self.assertFalse(win.compatible("3.12.4", 32, "win32", "cpython"))
        self.assertFalse(win.compatible("3.12.4", 64, "win-arm64", "cpython"))

    def test_old_venv_preserved_and_replaced_for_app(self):
        old = self.root / ".venv" / "Scripts" / "python.exe"
        old.parent.mkdir(parents=True)
        old.write_bytes(b"old environment")
        new = self.root / ".venv-smart" / "Scripts" / "python.exe"
        base = self.root / "Python312" / "python.exe"

        def call(args, **kwargs):
            if "venv" in args:
                self.assertEqual(args, [str(base), "-I", "-m", "venv", str(new.parents[1])])
                new.parent.mkdir(parents=True)
                new.touch()
                return subprocess.CompletedProcess(args, 0)
            exe = Path(args[0])
            version = "3.14.0" if exe == old else "3.12.10"
            probe = [str(exe), version, 64, "win-amd64", "cpython", True]
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps(probe).encode())

        with (
            patch.object(win, "find_python", return_value=base) as search,
            patch.object(win.subprocess, "run", side_effect=call),
        ):
            self.assertEqual(win.choose_env(self.root), new)
            self.assertEqual(win.choose_env(self.root), new)
            search.assert_called_once()
        self.assertEqual(old.read_bytes(), b"old environment")

    def test_no_compatible_runtime(self):
        with patch.object(win, "find_python", return_value=None):
            self.assertIsNone(win.choose_env(self.root))
        self.assertFalse((self.root / ".venv").exists())

    def test_offer_is_optional(self):
        with (
            patch.object(win.shutil, "which", return_value="winget.exe"),
            patch("builtins.input", return_value="n"),
            patch.object(win.subprocess, "run") as run,
        ):
            self.assertFalse(win.install_offer())
            run.assert_not_called()

    def test_existing_environment(self):
        exe = self.root / ".venv" / "Scripts" / "python.exe"
        exe.parent.mkdir(parents=True)
        exe.touch()
        with (
            patch.object(win, "inspect_python", return_value=exe),
            patch.object(win, "find_python") as search,
        ):
            self.assertEqual(win.choose_env(self.root), exe)
            search.assert_not_called()

    def test_versioned_launcher_fallback(self):
        exe = self.root / "python.exe"

        def probe(cmd):
            return exe if cmd == ["py.exe", "-3.11"] else None

        with (
            patch.object(win.shutil, "which", return_value="py.exe"),
            patch.object(win, "inspect_python", side_effect=probe),
        ):
            self.assertEqual(win.find_python(), exe)
