import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import connections as con
import model_catalog


class CliDiscoveryTests(unittest.TestCase):
    def test_configured_binary_is_authoritative(self):
        with tempfile.TemporaryDirectory() as folder:
            executable=Path(folder)/"custom-codex.exe"
            executable.touch()
            with patch.dict(os.environ,{"IP_STUDIO_CODEX":str(executable)}):
                self.assertEqual(con.cli_executable("codex"),str(executable))
                executable.unlink()
                self.assertIsNone(con.cli_executable("codex"))

    @unittest.skipUnless(os.name=="nt","Windows Explorer launch")
    def test_desktop_primitives_do_not_need_shell_path_or_host_environment(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            codex=root/"OpenAI/Codex/bin/abc/codex.exe"
            agy=root/"agy/bin/agy.exe"
            for binary in (codex,agy):
                binary.parent.mkdir(parents=True)
                binary.touch()
            (root/"OpenAI/Codex/bin/new-helper").mkdir()
            with patch.dict(os.environ,{"LOCALAPPDATA":folder,"APPDATA":folder,"CODEX_APP_RUNTIME_CLI_PATH":""}), \
                 patch.object(con.s,"runtime_path",return_value=Path(".")), patch.object(con.shutil,"which",return_value=None):
                self.assertEqual(con.cli_executable("codex"),str(codex))
                self.assertEqual(con.cli_executable("google"),str(agy))
                self.assertTrue(con.detected("codex"))
                self.assertTrue(con.detected("google"))

    def test_client_default_and_explicit_selection_remain_distinct(self):
        with patch.object(model_catalog,"catalog",return_value={"models":[{"id":"explicit"}],"default":"explicit"}):
            self.assertEqual(model_catalog.resolve("codex","direct",""),"")
            self.assertEqual(model_catalog.resolve("codex","direct","explicit"),"explicit")
            with self.assertRaisesRegex(ValueError,"模型"):
                model_catalog.resolve("codex","direct","unavailable")
