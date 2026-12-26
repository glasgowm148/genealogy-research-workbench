"""The browser runner keeps one browser/tab and preserves real audit failures."""
from __future__ import annotations

from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import signal
import os
import subprocess
from unittest.mock import Mock, patch

from tools.browser_check import BrowserOwner, PageAudits, PressureStop, browser_suite, flatten, supervise


class Page:
    def __init__(self, context):
        self.context, self.closed = context, False
        self.add_script_tag = Mock()
        self.goto = Mock()
        self.evaluate = Mock(return_value=True)
        self.main_frame = object()
        self.on = Mock()

    def close(self):
        self.closed = True
        self.context.pages.remove(self)

    def is_closed(self):
        return self.closed


class Context:
    def __init__(self):
        self.pages = []
        self.closed = []
        self.add_init_script = Mock()
        self.set_default_timeout = Mock()
        self.set_default_navigation_timeout = Mock()

    def on(self, name, listener):
        if name == 'close':
            self.closed.append(listener)

    def new_page(self):
        page = Page(self)
        self.pages.append(page)
        return page

    def close(self):
        for page in list(self.pages):
            page.close()
        for listener in self.closed:
            listener(self)
        self.closed.clear()


class BrowserRunnerTests(unittest.TestCase):
    def setUp(self):
        pressure = patch('tools.browser_check.memory_pressure', return_value=1)
        pressure.start()
        self.addCleanup(pressure.stop)
        self.browser = Mock(contexts=[])
        def context(**kwargs):
            value = Context()
            self.browser.contexts.append(value)
            return value
        self.browser.new_context.side_effect = context
        self.runtime = Mock()
        self.runtime.chromium.launch.return_value = self.browser
        self.factory = Mock()
        self.factory.return_value.start.return_value = self.runtime
        self.owner = BrowserOwner(self.factory, 'fictional axe source')
        self.owner.snapshot = Mock()

    def test_layout_only_context_does_not_preload_axe_in_every_document(self):
        browser = self.owner.start().chromium.launch()
        context = browser.new_context(preload_axe=False, reduced_motion="reduce")
        context.add_init_script.assert_not_called()
        self.browser.new_context.assert_called_once_with(reduced_motion="reduce")
        browser.new_context().add_init_script.assert_called_once_with(script='fictional axe source')
        self.owner.close()

    def test_fixture_leases_share_one_browser_and_release_only_their_contexts(self):
        first = self.owner.start().chromium.launch(headless=True)
        second = self.owner.start().chromium.launch(headless=True)
        context = first.new_context()
        page = context.new_page()
        first.close()
        self.assertTrue(page.is_closed())
        self.browser.close.assert_not_called()
        self.assertIsNotNone(second.new_context().new_page())
        self.assertEqual(1, self.owner.launches)
        self.factory.return_value.start.assert_called_once()
        self.runtime.chromium.launch.assert_called_once()
        self.owner.close()
        self.browser.close.assert_called_once()
        self.runtime.stop.assert_called_once()

    @patch.dict(os.environ, {'GENEALOGY_BROWSER_EXECUTABLE': '/local/headless-shell'})
    def test_comparison_only_runs_use_the_configured_local_browser_too(self):
        self.owner.start().chromium.launch(headless=True)
        self.runtime.chromium.launch.assert_called_once_with(
            headless=True, executable_path='/local/headless-shell', timeout=20000
        )
        self.owner.close()

    def test_context_manager_and_start_share_one_session_and_release_implicit_contexts(self):
        with self.owner as runtime:
            first = runtime.chromium.launch()
            page = first.new_page()
            self.assertEqual([page.context], first.contexts)
            page.close()
            self.assertEqual([], first.contexts)
            first.close()
        self.runtime.stop.assert_not_called()
        second = self.owner.start().chromium.launch()
        second.new_page()
        second.new_page()
        self.assertEqual(1, len(second.contexts))
        second.close()
        self.assertEqual([], second.contexts)
        self.owner.close()
        self.runtime.chromium.launch.assert_called_once()
        self.runtime.stop.assert_called_once()

    def test_resume_only_reuses_successful_audits_of_unchanged_pages_and_assets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'assets').mkdir()
            (root / 'assets/style.css').write_text('main {display:grid}')
            (root / 'index.html').write_text('<h1>Reader</h1>')
            (root / 'other.html').write_text('<h1>Other</h1>')
            first = PageAudits({}, 'axe')
            first.record(first.token(root, 'index.html', 390))
            previous = {'audited_pages': first.pages}
            again = PageAudits(previous, 'axe')
            self.assertTrue(again.passed(again.token(root, 'index.html', 390)))
            self.assertFalse(again.passed(again.token(root, 'index.html', 1440)))
            self.assertFalse(again.passed(again.token(root, 'other.html', 390)))
            self.assertFalse(again.passed(PageAudits(previous, 'other axe').token(root, 'index.html', 390)))
            (root / 'assets/style.css').write_text('main {display:flex}')
            self.assertFalse(again.passed(PageAudits(previous, 'axe').token(root, 'index.html', 390)))
            (root / 'index.html').write_text('<h1>Updated</h1>')
            self.assertFalse(again.passed(again.token(root, 'index.html', 390)))

    def test_default_suite_selects_every_opt_in_browser_test_only_once(self):
        # Discover only, with no test execution and no Playwright runtime.
        suite = browser_suite(unittest.TestLoader())
        ids = [test.id() for test in flatten(suite)]
        self.assertEqual(len(ids), len(set(ids)))
        selected = {'.'.join(name.split('.')[:2]) for name in ids}
        self.assertIn("test_research_page.ResearchPageBrowserTests", selected)
        self.assertIn("test_compare_connections.FormBrowserTests", selected)
        self.assertNotIn("test_compare_connections.FormPageTests", selected)
        self.assertTrue(any(name.startswith("test_browser_site.") for name in selected))
        if os.environ.get('GENEALOGY_BROWSER_TESTS') != '1':
            skipped = {test.id() for test in flatten(unittest.TestLoader().discover(str(Path(__file__).parents[1] / 'tests')))
                       if 'browser' in getattr(type(test), '__unittest_skip_why__', '').lower()}
            self.assertEqual(skipped, set(ids))

    def test_new_page_closes_previous_working_tab_before_creating_another(self):
        lease = self.owner.start().chromium.launch()
        first = lease.new_context().new_page()
        second = lease.new_context(java_script_enabled=False).new_page()
        self.assertTrue(first.is_closed())
        self.assertFalse(second.is_closed())
        self.assertEqual(1, self.owner.peak_pages)

    def test_preloaded_axe_is_checked_and_failure_is_never_silently_skipped(self):
        context = self.owner.start().chromium.launch().new_context()
        context.add_init_script.assert_called_once_with(script='fictional axe source')
        page = context.new_page()
        page.add_script_tag(content='fictional axe source')
        page.evaluate = Mock(return_value=False)
        with self.assertRaisesRegex(AssertionError, 'checker is unavailable'):
            page.add_script_tag(content='fictional axe source')

    def test_pressure_before_setup_stops_the_suite_without_starting_a_driver(self):
        with patch('tools.browser_check.memory_pressure', return_value=2), self.assertRaises(PressureStop):
            self.owner.start()
        self.factory.assert_not_called()
        self.assertTrue(self.owner.pressure_stop)

    def test_pressure_after_setup_stops_the_suite_without_starting_a_browser(self):
        runtime = self.owner.start()
        with patch('tools.browser_check.memory_pressure', return_value=2), self.assertRaises(PressureStop):
            runtime.chromium.launch()
        self.runtime.chromium.launch.assert_not_called()
        self.owner.close()
        self.runtime.stop.assert_called_once()

    def test_pressure_interrupts_the_next_operation_outside_the_navigation_listener(self):
        lease = self.owner.start().chromium.launch()
        page = lease.new_page()
        self.owner.snapshot = BrowserOwner.snapshot.__get__(self.owner)
        callback = page.on.call_args.args[1]
        with patch('tools.browser_check.memory_pressure', return_value=2), \
                patch('tools.browser_check.process_inventory', return_value=[]):
            for _ in range(10):
                callback(page.main_frame)
            self.assertTrue(self.owner.pressure_stop)
            with self.assertRaises(PressureStop):
                page.goto('https://example.invalid')
            with self.assertRaises(PressureStop):
                page.evaluate('axe.run(document)')
            with self.assertRaises(PressureStop):
                lease.new_page()
        self.owner.close()
        self.runtime.stop.assert_called_once()
        self.assertEqual('after cleanup', self.owner.snapshots[-1]['reason'])

    def test_service_cleanup_runs_even_when_the_browser_is_interrupted(self):
        service = Mock()
        self.owner.services.callback(service)
        self.owner.start().chromium.launch()
        self.runtime.stop.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.owner.close()
        service.assert_called_once()
        self.owner.snapshot.assert_called_with('after cleanup')

    def test_runtime_stops_and_final_inventory_runs_even_when_browser_close_fails(self):
        self.owner.start().chromium.launch()
        self.browser.close.side_effect = RuntimeError('fixture failure')
        with self.assertRaisesRegex(RuntimeError, 'fixture failure'):
            self.owner.close()
        self.runtime.stop.assert_called_once()
        self.owner.snapshot.assert_called_with('after cleanup')

    @patch('tools.browser_check.memory_pressure', return_value=2)
    @patch('tools.browser_check.subprocess.Popen')
    def test_memory_pressure_prevents_any_browser_worker_launch(self, launch, _):
        with self.assertRaisesRegex(SystemExit, 'no browser was launched'):
            supervise(SimpleNamespace(tests=[], receipt=Mock()))
        launch.assert_not_called()

    @patch('tools.browser_check.memory_pressure', return_value=2)
    @patch('tools.browser_check.subprocess.Popen')
    def test_blocked_resume_preserves_progress_and_prior_resource_snapshots(self, launch, _):
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory) / 'receipt.json'
            previous = '{"passed_test_ids":["working"],"resource_snapshots":[{"open_pages":0}]}'
            receipt.write_text(previous)
            with self.assertRaisesRegex(SystemExit, 'Previous receipt preserved'):
                supervise(SimpleNamespace(tests=[], receipt=receipt, resume=True))
            self.assertEqual(previous, receipt.read_text())
        launch.assert_not_called()

    @unittest.skipUnless(os.name != 'nt', 'POSIX owned process-group cleanup')
    @patch('tools.browser_check.os.killpg')
    @patch('tools.browser_check.time.time', side_effect=[0, 100])
    @patch('tools.browser_check.subprocess.Popen')
    def test_stalled_worker_gets_graceful_stop_then_only_its_owned_group_is_terminated(self, launch, _, kill_group):
        def signal_group(pid, signum):
            if signum == 0:
                raise ProcessLookupError
        kill_group.side_effect = signal_group
        process = launch.return_value
        process.pid = 12345
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired('owned worker', 10), -signal.SIGTERM]
        with self.assertRaises(TimeoutError):
            supervise(SimpleNamespace(tests=[], receipt=Path('/tmp/fictional-receipt.json'), collect_failures=True))
        self.assertIn('--collect-failures', launch.call_args.args[0])
        process.send_signal.assert_called_once_with(signal.SIGINT)
        self.assertEqual([(12345, signal.SIGTERM), (12345, 0)],
                         [call.args for call in kill_group.call_args_list])


if __name__ == '__main__':
    unittest.main()
