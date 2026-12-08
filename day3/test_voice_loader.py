"""The runner must not replace the pinned voice client's connection settings."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from day3.run_notebook import _patch_tts_retries


REFERENCE = '''def vx_load_edge_tts():
    module = _vx_importlib.import_module("edge_tts")
    module.LEGACY_OVERRIDE = "custom connection"
    return module

async def vx_edge_tts_stream(text, profile, attempts=3):
    failures = []
    for attempt in range(1, attempts + 1):
        try:
            return await speak(text)
        except Exception as exc:
            failures.append(f"attempt {attempt}: {type(exc).__name__}: {exc}")
            if attempt < attempts:
                print(f"⚠️ Ryan TTS retry {attempt}/{attempts - 1}: {type(exc).__name__}")
                await _vx_asyncio.sleep(1.5 * attempt)
'''


class VoiceLoaderTests(unittest.TestCase):
    def test_uses_installed_package_with_no_runtime_mutation(self):
        module = SimpleNamespace()
        loader = Mock(return_value=module)
        ns = {"_vx_importlib": SimpleNamespace(import_module=loader)}
        exec(_patch_tts_retries(REFERENCE), ns)
        self.assertIs(ns["vx_load_edge_tts"](), module)
        self.assertEqual(vars(module), {})
        loader.assert_called_once_with("edge_tts")
        self.assertEqual(ns["vx_edge_tts_stream"].__defaults__, (5,))

    def test_missing_package_does_not_install_a_new_version_midrun(self):
        loader = Mock(side_effect=ModuleNotFoundError("edge_tts"))
        ns = {"_vx_importlib": SimpleNamespace(import_module=loader)}
        exec(_patch_tts_retries(REFERENCE), ns)
        with self.assertRaises(ModuleNotFoundError):
            ns["vx_load_edge_tts"]()
        loader.assert_called_once_with("edge_tts")
