"""Run with python -m unittest discover -s tests in a Home Assistant environment."""

from pathlib import Path
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import yaml

from custom_components import simple_dreams as theme


class ThemeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "themes" / theme._THEME
        self.app = web.Application()

        async def register(configs):
            for config in configs:
                self.app.router.add_static(config.url_path, config.path)

        self.hass = SimpleNamespace(
            config=SimpleNamespace(path=self.root.joinpath),
            data={},
            http=SimpleNamespace(async_register_static_paths=AsyncMock(side_effect=register)),
            services=SimpleNamespace(async_call=AsyncMock()),
            async_add_executor_job=AsyncMock(side_effect=lambda job, *args: job(*args)),
        )

    async def test_install_reload_and_remove(self):
        await theme.async_setup_entry(self.hass, None)
        self.hass.services.async_call.assert_awaited_once_with(
            "frontend", "reload_themes", blocking=True
        )
        text = self.path.read_text()
        modes = yaml.safe_load(text)["Simple Dreams"]["modes"]
        self.assertEqual(set(modes), {"light", "dark"})
        urls = set(re.findall(r"""url\(['"]([^'"]+)['"]\)""", text))
        self.assertEqual(len(urls), 16)
        async with TestClient(TestServer(self.app)) as client:
            for url in urls:
                self.assertTrue(url.startswith("/simple_dreams/"))
                response = await client.get(url)
                self.assertEqual(response.status, 200)
                image = theme._ROOT / "static" / url.removeprefix("/simple_dreams/")
                self.assertEqual(await response.read(), image.read_bytes())
        await theme.async_unload_entry(self.hass, None)
        self.assertTrue(self.path.exists())
        self.path.write_bytes(theme._managed(b"old version"))
        await theme.async_setup_entry(self.hass, None)
        self.assertEqual(self.path.read_text(), text)
        self.hass.http.async_register_static_paths.assert_awaited_once()
        await theme.async_remove_entry(self.hass, None)
        self.assertFalse(self.path.exists())

    async def test_preserve_manual_edits(self):
        await theme.async_setup_entry(self.hass, None)
        edited = self.path.read_bytes() + b"# my edits\n"
        self.path.write_bytes(edited)
        with self.assertRaises(theme.ConfigEntryError):
            await theme.async_setup_entry(self.hass, None)
        with self.assertLogs(theme.__name__, level="WARNING"):
            await theme.async_remove_entry(self.hass, None)
        self.assertEqual(self.path.read_bytes(), edited)
