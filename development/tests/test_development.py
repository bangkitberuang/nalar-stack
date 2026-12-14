import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

DEV_DIR = Path(__file__).resolve().parents[1]
if str(DEV_DIR) not in sys.path:
    sys.path.insert(0, str(DEV_DIR))

import nalar_development as nd  # noqa: E402

SECRET_LEAK_RE = re.compile(
    r"(AIza[0-9A-Za-z_-]{20,}|sk-[0-9A-Za-z_-]{16,}|ms_live_[0-9A-Za-z_-]{8,}|gh[pousr]_[0-9A-Za-z_]{16,}|JWT_SECRET=|SESSION_SECRET=|STORAGE_ENCRYPTION_KEY=)"
)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _http_call(url, method="GET", payload=None):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(_NoRedirectHandler)
    try:
        with opener.open(req, timeout=15) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()


class DevelopmentHubDiscoveryTest(unittest.TestCase):
    def test_real_workspace_discovery_and_secret_scrubbing(self):
        workspace = Path(os.environ.get("NALAR_WORKSPACE_DIR", "/workspace"))
        t3_dir = Path(os.environ.get("T3CODE_HOME", "/data/t3"))
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_discovery.sqlite"
            store = nd.BoardStore(workspace, t3_dir, db_path, skip_probe=True)
            board = store.build_board({"authenticated": False, "user": None, "mode": "public"})

            self.assertEqual([c["id"] for c in board["columns"]], [
                "brainstorm", "ui_design", "development", "testing", "production", "issue"
            ])
            apps_by_slug = {app["slug"]: app for app in board["apps"]}
            self.assertGreater(len(apps_by_slug), 20)
            for expected in ("jagat", "gentra", "sawala", "galur", "bank-ide-inspirasi", "ai-music-studio"):
                self.assertIn(expected, apps_by_slug)
            self.assertEqual(apps_by_slug["ai-music-studio"]["stage"], "brainstorm")
            self.assertIn("ACE-Step 1.5", apps_by_slug["ai-music-studio"]["latestFeature"]["title"])

            self.assertGreater(board["summary"]["totalCommits"], 100)
            raw_json = json.dumps(board, ensure_ascii=False)
            self.assertIsNone(SECRET_LEAK_RE.search(raw_json))


class DevelopmentHubHttpApiTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "api_board.sqlite"
        self.workspace = Path(self.tmpdir.name) / "ws"
        self.t3_dir = Path(self.tmpdir.name) / "t3"
        (self.workspace / "demo-repo").mkdir(parents=True)
        (self.workspace / "demo-repo" / "README.md").write_text("# Demo Repo\nDemo app description.\n", encoding="utf-8")
        (self.t3_dir / "projects").mkdir(parents=True)

        self.store = nd.BoardStore(self.workspace, self.t3_dir, self.db_path, skip_probe=True)
        self.auth_state = {"authenticated": False, "user": None, "mode": "public"}

        def auth_verifier(_headers, _path):
            return dict(self.auth_state)

        handler_cls = nd.make_handler(
            self.store,
            base_path="/development",
            authelia_url="http://127.0.0.1:9091/api/authz/forward-auth",
            local_dev_admin=False,
            bind_host="0.0.0.0",
            auth_verifier=auth_verifier,
        )
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.port}/development"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmpdir.cleanup()

    def test_public_endpoints_and_401_admin_gate(self):
        status, headers, _ = _http_call(self.base_url)
        self.assertEqual(status, 308)
        self.assertEqual(headers.get("Location"), "/development/")

        status, headers, body = _http_call(f"{self.base_url}/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"ok")
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")

        self.assertTrue((DEV_DIR / "DESIGN.md").is_file())

        status, headers, body = _http_call(f"{self.base_url}/")
        self.assertEqual(status, 200)
        csp = headers.get("Content-Security-Policy", "")
        self.assertIn("https://fonts.googleapis.com", csp)
        self.assertIn("https://fonts.gstatic.com", csp)
        html = body.decode("utf-8")
        self.assertIn("Beruang Ecosystem", html)
        self.assertIn("detailDialog", html)

        status, _, body = _http_call(f"{self.base_url}/api/board")
        self.assertEqual(status, 200)
        board = json.loads(body.decode("utf-8"))
        self.assertFalse(board["auth"]["authenticated"])
        self.assertEqual(len(board["columns"]), 6)

        for method, path, payload in [
            ("POST", "/api/admin/move", {"slug": "demo-repo", "stage": "testing"}),
            ("POST", "/api/admin/apps", {"title": "Unauthorized App", "stage": "brainstorm"}),
            ("POST", "/api/admin/history", {"slug": "demo-repo", "kind": "fitur", "title": "Blocked"}),
            ("DELETE", "/api/admin/apps?slug=demo-repo", None),
        ]:
            code, _, _ = _http_call(f"{self.base_url}{path}", method=method, payload=payload)
            self.assertEqual(code, 401, f"Expected 401 for {method} {path}, got {code}")

    def test_admin_crud_ssrf_and_persistence(self):
        self.auth_state = {"authenticated": True, "user": "qa-admin", "mode": "authelia"}

        # Reject private/loopback URLs (SSRF check)
        for bad_url in ("http://127.0.0.1:8788", "http://169.254.169.254/latest/meta-data", "ftp://example.com"):
            code, _, err_body = _http_call(
                f"{self.base_url}/api/admin/apps",
                method="POST",
                payload={"title": "Bad URL", "publicUrl": bad_url},
            )
            self.assertEqual(code, 400, f"Bad URL {bad_url} should be rejected: {err_body}")

        # Create custom app in brainstorm
        code, _, body = _http_call(
            f"{self.base_url}/api/admin/apps",
            method="POST",
            payload={
                "title": "Ide Uji NALAR",
                "tagline": "Eksplorasi konsep integrasi baru",
                "description": "Ide eksperimen aplikasi internal.",
                "category": "Bank Ide",
                "stage": "brainstorm",
                "publicUrl": "https://ide-uji.bangkit.io",
                "stack": "Python + SQLite",
                "isCustom": True,
            },
        )
        self.assertEqual(code, 200)
        created = json.loads(body.decode("utf-8"))
        slug = created["slug"]
        self.assertEqual(slug, "ide-uji-nalar")

        # Move to testing
        code, _, body = _http_call(
            f"{self.base_url}/api/admin/move",
            method="POST",
            payload={"slug": slug, "stage": "testing", "position": 0},
        )
        self.assertEqual(code, 200)

        # Add manual history note
        code, _, body = _http_call(
            f"{self.base_url}/api/admin/history",
            method="POST",
            payload={
                "slug": slug,
                "kind": "fitur",
                "title": "Tambah halaman Kanban 6 kolom",
                "detail": "Verifikasi integrasi manual dan persistensi SQLite.",
            },
        )
        self.assertEqual(code, 200)
        board = json.loads(body.decode("utf-8"))["board"]
        app_map = {a["slug"]: a for a in board["apps"]}
        self.assertEqual(app_map[slug]["stage"], "testing")
        self.assertEqual(app_map[slug]["history"][0]["title"], "Tambah halaman Kanban 6 kolom")
        self.assertEqual(app_map[slug]["history"][0]["author"], "qa-admin")

        # Verify persistence across a fresh BoardStore instance reading the same SQLite DB
        fresh_store = nd.BoardStore(self.workspace, self.t3_dir, self.db_path, skip_probe=True)
        fresh_board = fresh_store.build_board({"authenticated": False, "user": None, "mode": "public"})
        fresh_map = {a["slug"]: a for a in fresh_board["apps"]}
        self.assertEqual(fresh_map[slug]["stage"], "testing")
        self.assertEqual(fresh_map[slug]["history"][0]["title"], "Tambah halaman Kanban 6 kolom")

        # Delete custom app
        code, _, body = _http_call(f"{self.base_url}/api/admin/apps?slug={slug}", method="DELETE")
        self.assertEqual(code, 200)
        after_del = json.loads(body.decode("utf-8"))["board"]
        self.assertNotIn(slug, {a["slug"] for a in after_del["apps"]})

    def test_static_asset_hot_reload_on_mtime_change(self):
        assets_dir = Path(self.tmpdir.name) / "assets_hot"
        assets_dir.mkdir(parents=True)
        for name in ("dashboard.html", "manifest.webmanifest", "sw.js", "offline.html"):
            (assets_dir / name).write_bytes((DEV_DIR / name).read_bytes())

        cache = nd.StaticAssetCache(assets_dir)
        self.assertIn(b"--st-brainstorm", cache["page"])

        updated_html = cache["page"] + b"\n<!-- hot-reload-marker -->\n"
        dash_file = assets_dir / "dashboard.html"
        dash_file.write_bytes(updated_html)
        st = dash_file.stat()
        os.utime(dash_file, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))

        self.assertIn(b"<!-- hot-reload-marker -->", cache["page"])


if __name__ == "__main__":
    unittest.main()
