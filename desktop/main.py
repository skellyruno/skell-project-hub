"""Native Windows shell; reuses the original HTML, CSS, and JavaScript dashboard."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sys
import traceback
import time

try:
    from .runtime_check import probe_pythonnet
except ImportError:
    from runtime_check import probe_pythonnet

try:
    from .storage import WorkspaceStore, storage_root
    from .world import discover
    from .world_summary import WorldSummaryBridge
    from .builder import BuildManager
    from .launcher import register, registration_state, valid_launch_url
    from .performance import measure
    from .release_review import export_review,validate
    from .release_status import verify_status,configured_key
    from .commerce_review import read_report
except ImportError:
    from storage import WorkspaceStore, storage_root
    from world import discover
    from world_summary import WorldSummaryBridge
    from builder import BuildManager
    from launcher import register, registration_state, valid_launch_url
    from performance import measure
    from release_review import export_review,validate
    from release_status import verify_status,configured_key
    from commerce_review import read_report

APP_VERSION = "2.3.0"
APP_ID = "uno.skellyr.projecthub"


def assets() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "web"
    return Path(__file__).resolve().parents[1]


class Bridge:
    def __init__(self, store: WorkspaceStore | None = None, world_bridge: WorldSummaryBridge | None = None):
        self.store = store if store is not None else WorkspaceStore()
        self.world_bridge = world_bridge if world_bridge is not None else WorldSummaryBridge(self.store)
        self._builder = None

    @property
    def builder(self):
        if self._builder is None:
            self._builder = BuildManager(self.store.root)
        return self._builder

    def close(self):
        if self._builder is not None:
            self._builder.shutdown()

    def release_review(self, metadata: dict) -> dict:
        # Native selection only, never read a JavaScript-provided file path.
        try:
            validate(metadata)
            import webview
            selection = webview.windows[0].create_file_dialog(webview.FOLDER_DIALOG)
            if not selection:
                return {"ok": False, "error": "Review folder selection cancelled"}
            return export_review(metadata, Path(selection[0]))
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:240]}

    def release_status_import(self, review_digest: str) -> dict:
        try:
            key=configured_key()
            if not key:
                return {"ok":False,"error":"Public status trust key is not provisioned"}
            import webview
            selection=webview.windows[0].create_file_dialog(webview.FOLDER_DIALOG)
            if not selection:
                return {"ok":False,"error":"Status import cancelled"}
            return verify_status(Path(selection[0]),review_digest,key)
        except Exception:
            return {"ok":False,"error":"Status signature, identity, freshness or selected files could not be verified"}

    def commerce_review_import(self) -> dict:
        # Native selection, no JS-supplied paths or private DB access.
        try:
            import webview
            selection=webview.windows[0].create_file_dialog(webview.OPEN_DIALOG,allow_multiple=False,file_types=("Commerce report (*.json)",))
            if not selection:
                return {"ok":False,"error":"Report selection cancelled"}
            return {"ok":True,"report":read_report(Path(selection[0]))}
        except Exception:
            return {"ok":False,"error":"Private commerce report could not be validated"}

    def builder_status(self) -> dict:
        return self.builder.status()

    def diagnostics_capture(self, seconds: int = 5) -> dict:
        # Called on demand through the native JS bridge, never a resident poller.
        return measure(seconds)

    def builder_link_folder(self, project_id: str) -> dict:
        # Never accept arbitrary JavaScript-provided folder paths.
        import webview
        selection = webview.windows[0].create_file_dialog(webview.FOLDER_DIALOG)
        if not selection:
            return {"ok": False, "error": "Folder selection cancelled"}
        return self.builder.link_folder(project_id, str(selection[0]))

    def builder_start(self, project_ids: list, with_tests: bool = True) -> dict:
        return self.builder.start(project_ids, with_tests=with_tests)

    def builder_cancel(self) -> dict:
        return self.builder.cancel()

    def builder_schedule(self, project_id: str, interval_minutes: int,
                         with_tests: bool, enabled: bool) -> dict:
        return self.builder.set_schedule(project_id, interval_minutes, with_tests, enabled)

    def builder_install(self, project_id: str, confirmed: bool) -> dict:
        if confirmed is not True:
            return {"ok": False, "error": "Explicit confirmation required"}
        import webview
        selection = webview.windows[0].create_file_dialog(webview.FOLDER_DIALOG)
        if not selection:
            return {"ok": False, "error": "Installation destination not selected"}
        return self.builder.install_artifact(project_id, str(selection[0]), confirmed=True)

    def builder_rollback(self, project_id: str, confirmed: bool) -> dict:
        return self.builder.rollback_install(project_id, confirmed=confirmed)

    def launcher_status(self) -> dict:
        return registration_state(Path(sys.executable))

    def launcher_manage(self, enabled: bool) -> dict:
        if not isinstance(enabled, bool):
            return {"ok": False, "error": "Explicit boolean required"}
        if not getattr(sys, "frozen", False):
            return {"ok": False, "error": "Launcher registration requires the packaged Windows EXE"}
        return register(Path(sys.executable), unregister=not enabled)

    def load_workspace(self) -> dict:
        return self.store.load()

    def save_workspace(self, raw: str) -> dict:
        result = self.store.save_workspace(raw)
        if result.get("ok") and self.world_bridge.enabled():
            # The opt-in summary is only aggregate counts, updated on saves.
            self.world_bridge.publish()
        return result

    def save_snapshots(self, raw: str) -> dict:
        return self.store.save_snapshots(raw)

    def world_status(self) -> dict:
        status = discover()
        status["summary_sharing"] = self.world_bridge.status()
        return status

    def set_world_summary_sharing(self, enabled: bool) -> dict:
        # Called only by an explicit user-clicked action in Project Hub.
        return self.world_bridge.set_enabled(enabled)

    def choose_project_folder(self) -> str:
        import webview
        results = webview.windows[0].create_file_dialog(webview.FOLDER_DIALOG)
        return str(results[0]) if results else ""

    def open_project_folder(self, path: str) -> dict:
        # This method is only called by an explicit button in the local app UI.
        if not isinstance(path, str) or not path or len(path) > 4096:
            return {"ok": False, "error": "No valid folder selected"}
        folder = Path(path)
        if not folder.is_dir():
            return {"ok": False, "error": "Folder not found"}
        if sys.platform != "win32":
            return {"ok": False, "error": "Open folder is available in the Windows application"}
        try:
            os.startfile(str(folder))  # type: ignore[attr-defined]
            return {"ok": True}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}


def self_test() -> int:
    paths = [assets() / name for name in ("index.html", "styles.css", "seed.js", "app.js")]
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        print("Missing dashboard assets:", ", ".join(missing))
        return 1
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as td:
        store = WorkspaceStore(Path(td))
        sample = json.dumps({"schema": 1, "projects": [], "comparisons": [], "changes": [], "settings": {}})
        if not store.save_workspace(sample)["ok"] or store.load()["workspace"] != sample:
            print("Workspace persistence self-test failed")
            return 1
    print("PASS: dashboard assets present; workspace persistence works")
    return 0


def startup_failure(message: str, *, interactive: bool) -> None:
    """Log a failure outside the installation folder, leaving project data intact."""
    try:
        folder = storage_root()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'startup-error.log').write_text(message[:16000], encoding='utf-8')
    except OSError:
        pass
    if interactive and sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                None, 'Project Hub could not open.\n\n' + message[:1400]
                + '\n\nIf you trust this download, unblock the ZIP and extract again, '
                  'or run Repair-Project-Hub.cmd in the extracted folder.\n\n'
                  'Your project data has not been changed.',
                'SKELL Project Hub - Startup error', 0x10)
        except Exception:
            pass


def run_gui(*, smoke: bool = False, profile: bool = False) -> int:
    diagnosis = probe_pythonnet()
    if not diagnosis['ok']:
        startup_failure(diagnosis['message'], interactive=not smoke)
        return 1
    bridge = None
    try:
        import webview
        bridge = Bridge()
        root = storage_root()
        root.mkdir(parents=True, exist_ok=True)
        started_at = time.perf_counter()
        window = webview.create_window(
            'SKELL Project Hub', str(assets() / 'index.html'), js_api=bridge,
            width=1060, height=730, min_size=(830, 580),
            background_color='#0b100e', text_select=True)
        result = {'ok': False, 'error': 'WebView2 page did not load'}

        def smoke_window():
            try:
                if not window.events.loaded.wait(20):
                    result['error'] = 'Timed out waiting for WebView2 document'
                elif window.evaluate_js('Boolean(document.querySelector("[data-nav=developer]"))'):
                    result['ok'] = True
                    if profile:
                        startup_seconds = round(time.perf_counter() - started_at, 3)
                        # Allow WebView2 and descendants to settle after the first page paint.
                        time.sleep(3.0)
                        diagnostic = measure(5)
                        report = {
                            "schema": "skell-projecthub-ci-profile/1",
                            "startup_seconds": startup_seconds,
                            "warmup_seconds": 3.0,
                            "diagnostic": diagnostic,
                            "note": "Windows GitHub runner only; no claim about your own PC or FL Studio."
                        }
                        try:
                            (root / 'profile-smoke.json').write_text(
                                json.dumps(report, indent=2), encoding='utf-8')
                        except OSError as write_error:
                            result['ok'] = False
                            result['error'] = 'Could not record CI process profile: ' + str(write_error)
                        if not diagnostic.get('ok'):
                            result['ok'] = False
                            result['error'] = diagnostic.get('error', 'Process measurement failed')
                else:
                    result['error'] = 'Project Hub navigation is missing'
            except Exception as error:
                result['error'] = str(error)
            finally:
                try:
                    window.destroy()
                except Exception:
                    pass

        webview.start(smoke_window if smoke else None,
                      gui='edgechromium' if sys.platform == 'win32' else None,
                      private_mode=False, storage_path=str(root / 'webview'), debug=False)
        if smoke and not result['ok']:
            startup_failure(result['error'], interactive=False)
            return 1
        return 0
    except Exception:
        startup_failure(traceback.format_exc(), interactive=not smoke)
        return 1
    finally:
        if bridge is not None:
            bridge.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="SKELL Project Hub native desktop application")
    parser.add_argument("--self-test", action="store_true", help="Check bundle assets and persistence")
    parser.add_argument("--runtime-probe", action="store_true", help="Verify the packaged Windows .NET bridge")
    parser.add_argument("--gui-smoke-test", action="store_true", help="Open and validate the real WebView2 window")
    parser.add_argument("--profile-smoke", action="store_true", help="Capture a short real Windows WebView2 process profile")
    parser.add_argument("--from-skellworld", nargs="?", const="", default=None)
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if args.runtime_probe:
        result = probe_pythonnet()
        if not result['ok']:
            startup_failure(result['message'], interactive=False)
        return 0 if result['ok'] else 1
    if args.from_skellworld is not None and not valid_launch_url(args.from_skellworld):
        startup_failure('Invalid SkellWorld URL', interactive=False)
        return 1
    if not (assets() / 'index.html').is_file():
        startup_failure('Project Hub assets are missing', interactive=not args.gui_smoke_test)
        return 1
    return run_gui(smoke=args.gui_smoke_test or args.profile_smoke,
                   profile=args.profile_smoke)


if __name__ == "__main__":
    raise SystemExit(main())
