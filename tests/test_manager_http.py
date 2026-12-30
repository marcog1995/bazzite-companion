"""Local API access: session token, one-time browser links and route tables."""
from http.client import HTTPConnection
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from build_release import SRC_DIR, build_pyz, current_version
import manager_fixture

sys.path.insert(0, str(SRC_DIR))
import release_manager


class ManagerHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        payload = work/'payload'
        release_manager.extract_payload(build_pyz(current_version(), work), payload)
        cls.manager = manager_fixture.load_manager(payload)

    def setUp(self):
        self.enterContext(patch.object(Path, 'home', return_value=Path(self.enterContext(tempfile.TemporaryDirectory()))))
        http = self.manager.manager_http
        self.server = http.LocalServer(('127.0.0.1', 0), http.Handler)
        self.server.secret = 'session-secret'
        worker = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval':.02}, daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def test_first_activation_keeps_browser_code_before_destination(self):
        window = self.manager.manager_window
        url = 'http://localhost/?code=one#overview'
        for mode, target in [('mini','?code=one&mode=mini#overview'),('full','?code=one#screens')]:
            load = Mock()
            window._load_mode({'loaded':False},url,mode,'screens',load,self.fail)
            load.assert_called_once_with('http://localhost/'+target)

    def test_toolkit_mode_switch_reuses_loaded_page(self):
        switch = self.manager.manager_window._load_mode
        load, execute = Mock(), Mock()
        state = {'loaded':False}
        switch(state,'http://localhost/?code=one','mini','',load,execute)
        switch(state,'http://localhost/?code=one','full','manager-settings',load,execute)
        load.assert_called_once_with('http://localhost/?code=one&mode=mini')
        self.assertIn('setManagerMode("full","manager-settings")',execute.call_args.args[0])

    def test_popup_requires_readiness_not_just_a_child_process(self):
        window = self.manager.manager_window
        from io import BytesIO
        for signal,expected in [(b'',False),(b'1',True)]:
            proc=Mock(stdin=BytesIO(),stdout=BytesIO(signal))
            proc.poll.return_value=None
            with patch.dict(window.os.environ,WAYLAND_DISPLAY='fixture'), \
                    patch.object(window,'_tray_panel_edge',return_value='top'), \
                    patch.object(window.subprocess,'Popen',return_value=proc), \
                    patch.object(window.select,'select',return_value=([proc.stdout],[],[])):
                popup=window._AnchoredPopup()
                self.assertEqual(popup.open('http://127.0.0.1:8080/'),expected)
                self.assertEqual(popup.is_open(),expected)
                popup.close()
                proc.wait.assert_called_once()

    def get(self, path, **headers):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request('GET', path, headers={key.replace('_', '-'):value for key, value in headers.items()})
        reply = connection.getresponse()
        return reply.status, dict(reply.getheaders()), reply.read()

    def test_cancel_picker_and_discard_dropped_file(self):
        files = self.manager.manager_http.manager_files
        key = 'a'*32
        directory = Path.home()/key
        directory.mkdir(mode=0o700)
        path = directory/'dropped'
        path.write_text('fixture')
        self.server.transfer_paths[key] = path
        self.server.transfer_uploads[key] = directory
        self.server.choose_transfer_files = lambda _: []
        with (patch.object(files.manager_components,'component_enabled',return_value=True),
              patch.object(files.manager_components,'file_transfer_ready',return_value=True)):
            files.manage_file_transfer(self.server,dict(operation='choose'))
            self.assertEqual(self.server.transfer_paths[key],path)
            files.manage_file_transfer(self.server,dict(operation='discard',id=key))
            self.assertFalse(directory.exists())
            self.assertFalse(self.server.transfer_uploads)

    def test_concurrent_reset_consumes_preview_once(self):
        routes = self.manager.manager_routes
        with (patch.object(routes.manager_install,'reset_preview',return_value={}),
              patch.object(routes.manager_install,'reset_start') as start):
            token = routes.post_reset_preview(self.server,dict(mode='reset'))['resetToken']
            barrier = threading.Barrier(2)
            rejected = []
            def consume():
                barrier.wait()
                try:
                    routes.post_reset_start(self.server,dict(resetToken=token,mode='reset',confirmation='RESET',confirmed=True))
                except ValueError:
                    rejected.append(True)
            threads = [threading.Thread(target=consume) for _ in range(2)]
            for worker in threads:
                worker.start()
            for worker in threads:
                worker.join()
            start.assert_called_once()
            self.assertEqual(rejected,[True])

    def test_startup_fetch_once_per_server_even_with_a_warm_cache(self):
        routes = self.manager.manager_routes
        feed = self.manager.manager_http.release_feed
        prefs = {'startupCheck':True, 'updateCheck':True}
        def serve(server, **kwargs):
            for _ in range(2):
                result = routes.get_update_check(server, '')
                self.assertTrue(result['checked'])
            routes.get_update_check(server, 'periodic=1')
        with (patch.object(self.manager.manager_http.LocalServer, 'serve_forever', serve),
              patch.object(self.manager.manager_state,'reconcile_after_reboot'),
              patch.object(self.manager.core.ALIASES,'sync_aliases'),
              patch.object(routes.manager_preferences,'settings',return_value=prefs),
              patch.object(feed,'fetch',return_value=[]) as fetch):
            for index in (1, 2):
                self.manager.serve(no_browser=True)
                self.assertEqual(fetch.call_count, index)
            prefs['startupCheck']=False
            self.manager.serve(no_browser=True)
            self.assertEqual(fetch.call_count, 2)
            routes.post_update_check(None,{})
            self.assertEqual(fetch.call_count, 3)

    def test_failed_get_returns_private_error_and_shutdown_releases_socket(self):
        http = self.manager.manager_http
        with (patch.dict(http.manager_routes.GET_ROUTES, {'/api/test':Mock(side_effect=AssertionError('private'))}),
              patch.object(http.bcm_log,'record') as record):
            status, _, body = self.get('/api/test?private', X_Bazzite_Token=self.server.secret)
            self.assertEqual(status,500)
            self.assertNotIn(b'private',body)
            self.assertEqual(record.call_args.args[:2], ('manager-api','/api/test'))
        self.server.shutdown()
        watcher = self.server._changes = Mock()
        watcher.close.side_effect = OSError('fixture')
        with self.assertRaises(OSError):
            self.server.server_close()
        self.assertEqual(self.server.socket.fileno(),-1)
        self.assertIsNone(self.server.change_watcher())
        self.server.server_close()
        watcher.close.assert_called_once_with()

    def test_browser_link_works_once_and_never_contains_the_token(self):
        link = self.server.browser_url(f'http://127.0.0.1:{self.server.server_port}/?token=session-secret#guides')
        self.assertNotIn('session-secret', link)
        self.assertTrue(link.endswith('#guides'))
        path = '/open' + link.split('/open')[1].partition('#')[0]
        status, headers, _ = self.get(path)
        self.assertEqual((status, headers['Location']), (303, '/'))
        self.assertIn('HttpOnly; SameSite=Strict', headers['Set-Cookie'])
        self.assertEqual(self.get(path)[0], 403)
        cookie = headers['Set-Cookie'].partition(';')[0]
        status, _, page = self.get('/', Cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn(b"const TOKEN='session-secret'", page)
        # The cookie opens the page only. API calls still need the token header.
        self.assertEqual(self.get('/api/hotkeys', Cookie=cookie)[0], 403)

    def test_expired_links_foreign_hosts_and_wrong_cookies_are_refused(self):
        with patch.object(self.manager.manager_http.time, 'monotonic', return_value=100):
            link = self.server.browser_url('http://127.0.0.1/')
        with patch.object(self.manager.manager_http.time, 'monotonic', return_value=161):
            self.assertEqual(self.get('/open' + link.split('/open')[1])[0], 403)
        self.assertEqual(self.get('/open?code=')[0], 403)
        self.assertEqual(self.get('/')[0], 403)
        name = f'bcm_manager_{self.server.server_port}'
        self.assertEqual(self.get('/?token=session-secret',Host='attacker.example')[0],403)
        self.assertEqual(self.get('/', Cookie=name+'=wrong')[0], 403)
        self.assertEqual(self.get('/', Cookie=name+'=session-secret', Host='attacker.example')[0], 403)

    def test_route_tables_are_callable_and_unknown_routes_are_reported(self):
        routes = self.manager.manager_routes
        for table in (routes.GET_ROUTES, routes.POST_ROUTES, routes.REMOTE_OPERATIONS):
            self.assertTrue(all(callable(handler) for handler in table.values()))
        self.assertEqual(self.get('/api/unknown', X_Bazzite_Token='session-secret')[0], 404)
        with self.assertRaisesRegex(ValueError, 'Unknown Remote operation'):
            routes.post_lan_remote(self.server, {'operation':['invite']})

    def test_mini_page_and_window_commands(self):
        status, headers, page = self.get('/?token=session-secret&mode=mini')
        self.assertEqual(status, 200)
        self.assertIn('Content-Security-Policy', headers)
        self.assertIn(b'id="miniPanel"', page)
        routes = self.manager.manager_routes
        self.assertEqual(routes.post_window_expand(self.server, {'page': 'screens'}), {'ok': True, 'page': 'screens'})
        self.assertEqual(self.server.window_commands.get_nowait(), ('expand', 'screens'))
        self.assertEqual(routes.post_window_compact(self.server, {}), {'ok': True})
        self.assertEqual(self.server.window_commands.get_nowait(), ('compact', ''))
        with self.assertRaises(ValueError):
            routes.post_window_expand(self.server, {'page': 'not-a-page'})


if __name__ == '__main__':
    unittest.main()
