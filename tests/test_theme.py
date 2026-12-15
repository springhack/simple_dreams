"""Run with python -m unittest discover -s tests in a Home Assistant environment."""

from pathlib import Path
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock
from xml.etree import ElementTree

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from PIL import Image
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

        self.entry = Mock(options={})
        self.hass = SimpleNamespace(
            config=SimpleNamespace(path=self.root.joinpath),
            data={},
            http=SimpleNamespace(async_register_static_paths=AsyncMock(side_effect=register)),
            services=SimpleNamespace(async_call=AsyncMock()),
            async_add_executor_job=AsyncMock(side_effect=lambda job, *args: job(*args)),
        )

    def test_brand_icons(self):
        for name, size in (("icon.png", 256), ("icon@2x.png", 512)):
            with Image.open(theme._ROOT / "brand" / name) as icon:
                self.assertEqual(icon.format, "PNG")
                self.assertEqual(icon.size, (size, size))
                self.assertEqual(icon.convert("RGBA").getchannel("A").getextrema(), (0, 255))

    def test_landscapes_are_self_contained_vector_art(self):
        modes = yaml.safe_load(theme.render_theme({}))["Simple Dreams"]["modes"]
        for mode, name, height in (("light", "day.svg", 990), ("dark", "night.svg", 900)):
            with self.subTest(mode=mode):
                self.assertIn(f"/simple_dreams/backgrounds/{name}", modes[mode]["background-image"])
                svg = ElementTree.parse(theme._ROOT / "static/backgrounds" / name).getroot()
                self.assertEqual(svg.attrib["viewBox"], f"0 0 1600 {height}")
                self._check_vector(svg)

    def _check_vector(self, svg):
        ids = {el.get("id") for el in svg.iter() if el.get("id")}
        self.assertIsNotNone(svg.find(".//{*}path"))
        for el in svg.iter():
            self.assertNotIn(el.tag.split("}")[-1], {"image", "filter", "script", "foreignObject"})
            for attr, value in el.attrib.items():
                if attr.endswith("href"):
                    self.assertTrue(value.startswith("#"))
                    self.assertIn(value[1:], ids)
                if value.startswith("url("):
                    self.assertTrue(value.startswith("url(#"))
                    self.assertIn(value[5:-1], ids)

    def test_ios_viewport_background(self):
        for options in ({}, {"dark": {"blur": 20}, "light": {"opacity": 40}}):
            modes = yaml.safe_load(theme.render_theme(options))["Simple Dreams"]["modes"]
            for mode, values in modes.items():
                with self.subTest(mode=mode, options=options):
                    background = values["lovelace-background"]
                    # HA splits on spaces to enable its Safari fixed background layer.
                    self.assertIn("fixed", background.split(" "))
                    self.assertIn("center bottom", background)

    def test_portrait_follows_mode_and_respects_custom_backgrounds(self):
        modes = yaml.safe_load(theme.render_theme({}))["Simple Dreams"]["modes"]
        for mode, values in modes.items():
            self.assertIn(f"{mode}_portrait.jpg", values["simple-dreams-portrait"])
            self.assertIn("var(--simple-dreams-portrait)", values["lovelace-background"])
        options = {
            "dark": {"background": "/local/my.jpg"},
            "light": {"overrides": "background-image: none"},
        }
        modes = yaml.safe_load(theme.render_theme(options))["Simple Dreams"]["modes"]
        for values in modes.values():
            self.assertEqual(values["simple-dreams-portrait"], "none")

    async def test_install_reload_and_remove(self):
        await theme.async_setup_entry(self.hass, self.entry)
        self.hass.services.async_call.assert_awaited_once_with(
            "frontend", "reload_themes", blocking=True
        )
        text = self.path.read_text()
        modes = yaml.safe_load(text)["Simple Dreams"]["modes"]
        self.assertEqual(set(modes), {"light", "dark"})
        urls = set(re.findall(r"""url\(['"]([^'"]+)['"]\)""", text))
        self.assertEqual(len(urls), 18)
        async with TestClient(TestServer(self.app)) as client:
            for url in urls:
                self.assertTrue(url.startswith("/simple_dreams/"))
                response = await client.get(url)
                self.assertEqual(response.status, 200)
                image = theme._ROOT / "static" / url.removeprefix("/simple_dreams/")
                self.assertEqual(await response.read(), image.read_bytes())
        await theme.async_unload_entry(self.hass, self.entry)
        self.assertTrue(self.path.exists())
        self.path.write_bytes(theme._managed(b"old version"))
        await theme.async_setup_entry(self.hass, self.entry)
        self.assertEqual(self.path.read_text(), text)
        self.hass.http.async_register_static_paths.assert_awaited_once()
        await theme.async_remove_entry(self.hass, self.entry)
        self.assertFalse(self.path.exists())

    async def test_preserve_manual_edits(self):
        await theme.async_setup_entry(self.hass, self.entry)
        edited = self.path.read_bytes() + b"# my edits\n"
        self.path.write_bytes(edited)
        with self.assertRaises(theme.ConfigEntryError):
            await theme.async_setup_entry(self.hass, self.entry)
        with self.assertLogs(theme.__name__, level="WARNING"):
            await theme.async_remove_entry(self.hass, self.entry)
        self.assertEqual(self.path.read_bytes(), edited)

    async def test_update_listener_and_reset(self):
        await theme.async_setup_entry(self.hass, self.entry)
        listener = self.entry.add_update_listener.call_args.args[0]
        self.entry.options = {
            "dark": {"blur": 24, "opacity": 35, "radius": 12, "shadow": 0},
            "light": {"blur": 0, "weather": False, "border": 3},
            "css": "ha-card { color: red; }",
        }
        await listener(self.hass, self.entry)
        result = yaml.safe_load(self.path.read_text())["Simple Dreams"]
        self.assertEqual(result["card-mod-theme"], "Simple Dreams")
        self.assertIn("backdrop-filter", result["card-mod-card"])
        self.assertIn("color: red", result["card-mod-card"])
        dark, light = result["modes"]["dark"], result["modes"]["light"]
        self.assertEqual(dark["simple-dreams-filter"], "blur(24px)")
        self.assertEqual(light["simple-dreams-filter"], "none")
        self.assertEqual(dark["ha-card-background"], "rgba(26, 40, 55, 0.35)")
        self.assertEqual(dark["ha-card-border-radius"], "12px")
        self.assertEqual(dark["ha-card-box-shadow"], "none")
        self.assertEqual(light["ha-card-border-width"], "3px")
        self.assertNotIn("weather-icon-sunny", light)
        self.assertIn("weather-icon-sunny", dark)
        self.entry.options = {}
        await listener(self.hass, self.entry)
        self.assertEqual(self.path.read_bytes(), theme._managed(theme.render_theme({})))
