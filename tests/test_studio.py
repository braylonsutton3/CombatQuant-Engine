"""Local upload boundary, real engine, downloads and session persistence."""

import io
import re
import subprocess
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from studio.app import EXPORTS, build


class StudioTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.client = build(self.root).test_client()
        self.client.environ_base["HTTP_HOST"] = "127.0.0.1"
        self.base = "http://127.0.0.1"
        page = self.client.get("/", base_url=self.base)
        self.headers = {"X-Studio": re.search(r'"X-Studio":\s*"([^"]+)"', page.text)[1]}

    def send(self, name, data):
        return self.client.post(
            "/sessions",
            base_url=self.base,
            headers=self.headers,
            data={"video": (io.BytesIO(data), name)},
        )

    def test_private(self):
        self.assertEqual(
            self.client.post("/sessions", base_url=self.base).status_code, 403
        )
        self.assertEqual(
            self.client.get("/", base_url="http://foreign.example").status_code, 403
        )
        self.assertEqual(self.send("wrong.txt", b"invalid").status_code, 400)
        self.assertEqual(
            self.client.get("/sessions/bad", base_url=self.base).status_code, 404
        )

    def test_pipeline(self):
        clip = self.root / "test.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=size=320x240:rate=24",
                "-frames:v",
                "5",
                str(clip),
            ],
            check=True,
        )
        posted = self.send("../../test.mp4", clip.read_bytes())
        self.assertEqual(posted.status_code, 202)
        self.assertEqual(posted.json["name"], "test.mp4")
        route = "/sessions/" + posted.json["id"]
        for _ in range(300):
            state = self.client.get(route, base_url=self.base).json
            if state["state"] in ("Ready", "Failed"):
                break
            time.sleep(0.2)
        self.assertEqual(state["state"], "Ready")
        self.assertEqual(state["frames"], 5)
        self.assertEqual(
            self.client.get(route + "/engine.log", base_url=self.base).status_code, 404
        )
        with (
            self.client.get(route + "/videos.zip", base_url=self.base) as response,
            zipfile.ZipFile(io.BytesIO(response.data)) as z,
        ):
            self.assertEqual(set(z.namelist()), set(EXPORTS))
            for filename in EXPORTS:
                with self.client.get(
                    route + "/" + filename,
                    base_url=self.base,
                    headers={"Range": "bytes=0-31"},
                ) as video:
                    self.assertEqual(video.status_code, 206)
                    self.assertEqual(video.data, z.read(filename)[:32])
        self.assertEqual(
            build(self.root)
            .test_client()
            .get("/sessions", base_url=self.base)
            .json[0]["id"],
            state["id"],
        )
