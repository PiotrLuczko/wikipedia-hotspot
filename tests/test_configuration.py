"""The playbook and the files it deploys must agree on the Pi's address, the Kiwix port and the Wi-Fi interface."""
import ipaddress
import pathlib
import unittest
import urllib.parse

from tests.hotspot_files import (
    FILES,
    REPOSITORY,
    copied_sources,
    kiwix_serve_arguments,
    read_ini,
    read_nginx_redirects,
    read_play,
    read_settings,
    task_named,
)

CAPTIVE_PORTAL_PROBES = ["/generate_204", "/hotspot-detect.html", "/connecttest.txt", "/ncsi.txt", "/success.txt"]

PLAY = read_play()
ACCESS_POINT_ADDRESS = ipaddress.ip_address(PLAY["vars"]["ap_ip"])
ACCESS_POINT_INTERFACE = ipaddress.ip_interface(read_ini("10-wlan0.network")["Network"]["Address"])
KIWIX_PORT = int(kiwix_serve_arguments()["--port"])
KIWIX_URL = f"http://{ACCESS_POINT_ADDRESS}:{KIWIX_PORT}/"
DNSMASQ = read_settings("dnsmasq.conf")
HOSTAPD = read_settings("hostapd.conf")


class DeployedFilesTest(unittest.TestCase):
    def test_every_file_the_playbook_copies_is_in_the_repository(self):
        missing = [source for source in copied_sources(PLAY) if not (REPOSITORY / source).is_file()]
        self.assertEqual(missing, [])

    def test_every_file_in_files_is_deployed(self):
        deployed = {pathlib.Path(source).name for source in copied_sources(PLAY)}
        self.assertEqual(sorted(path.name for path in FILES.iterdir()), sorted(deployed))


class AccessPointAddressTest(unittest.TestCase):
    def test_wlan0_gets_the_address_the_playbook_declares(self):
        self.assertEqual(ACCESS_POINT_INTERFACE.ip, ACCESS_POINT_ADDRESS)

    def test_dhcp_offers_the_pi_as_gateway_and_dns_server(self):
        self.assertIn(f"3,{ACCESS_POINT_ADDRESS}", DNSMASQ["dhcp-option"])
        self.assertIn(f"6,{ACCESS_POINT_ADDRESS}", DNSMASQ["dhcp-option"])

    def test_every_domain_resolves_to_the_pi(self):
        self.assertEqual(DNSMASQ["address"], [f"/#/{ACCESS_POINT_ADDRESS}"])

    def test_dhcp_range_lies_in_the_access_point_network_and_leaves_out_the_pi(self):
        first, last = dhcp_range()
        self.assertIn(first, ACCESS_POINT_INTERFACE.network)
        self.assertIn(last, ACCESS_POINT_INTERFACE.network)
        self.assertFalse(first <= ACCESS_POINT_ADDRESS <= last)

    def test_dhcp_has_an_address_for_every_client_hostapd_admits(self):
        first, last = dhcp_range()
        pool_size = int(last) - int(first) + 1
        self.assertGreaterEqual(pool_size, int(HOSTAPD["max_num_sta"][0]))


class CaptivePortalTest(unittest.TestCase):
    def test_every_redirect_leads_to_kiwix(self):
        self.assertEqual({target for _, target in read_nginx_redirects().values()}, {KIWIX_URL})

    def test_the_probes_of_android_apple_windows_and_firefox_are_answered(self):
        self.assertLessEqual(set(CAPTIVE_PORTAL_PROBES) | {"/"}, set(read_nginx_redirects()))

    def test_the_playbook_expects_the_status_nginx_returns(self):
        statuses = {status for status, _ in read_nginx_redirects().values()}
        self.assertEqual(statuses, {task_named(PLAY, "Verify nginx redirect")["uri"]["status_code"]})


class KiwixTest(unittest.TestCase):
    def test_kiwix_serves_the_library_the_playbook_builds(self):
        self.assertEqual(kiwix_serve_arguments()["--library"], f"{PLAY['vars']['zim_dir']}/library.xml")

    def test_the_playbook_checks_kiwix_on_its_port(self):
        url = urllib.parse.urlsplit(task_named(PLAY, "Verify Kiwix is responding")["uri"]["url"])
        self.assertEqual(url.port, KIWIX_PORT)

    def test_every_zim_file_is_named_after_its_download(self):
        for zim in PLAY["vars"]["zim_files"]:
            with self.subTest(zim["file"]):
                self.assertEqual(pathlib.PurePosixPath(urllib.parse.urlsplit(zim["url"]).path).name, zim["file"])


class WirelessInterfaceTest(unittest.TestCase):
    def test_hostapd_dnsmasq_networkd_and_network_manager_agree_on_the_interface(self):
        interface = HOSTAPD["interface"][0]
        self.assertEqual(DNSMASQ["interface"], [interface])
        self.assertEqual(read_ini("10-wlan0.network")["Match"]["Name"], interface)
        unmanaged = read_ini("unmanage-wlan0.conf")["keyfile"]["unmanaged-devices"]
        self.assertEqual(unmanaged, f"interface-name:{interface}")


def dhcp_range():
    """The first and the last address dnsmasq hands out."""
    first, last, *_ = DNSMASQ["dhcp-range"][0].split(",")
    return ipaddress.ip_address(first), ipaddress.ip_address(last)


if __name__ == "__main__":
    unittest.main()
