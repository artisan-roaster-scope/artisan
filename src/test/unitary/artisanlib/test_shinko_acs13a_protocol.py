"""Wire protocol and legacy device identity, without Qt or a connected roaster."""

import unittest

from artisanlib.shinko_acs13a import (
    parse_pv_response, parse_read_response, pv_request, read_request,
    resolve_device_id, timer_state,
)


class ACS13AProtocolTests(unittest.TestCase):
    def test_captured_pv_exchange(self) -> None:
        self.assertEqual(pv_request(0), bytes.fromhex('02 20 20 20 30 30 38 30 44 38 03'))
        self.assertEqual(parse_pv_response(
            bytes.fromhex('06 20 20 20 30 30 38 30 30 30 41 38 46 46 03'), 0), 168)

    def test_rejects_corrupt_response(self) -> None:
        with self.assertRaisesRegex(ValueError, 'checksum'):
            parse_pv_response(bytes.fromhex('06 20 20 20 30 30 38 30 30 30 41 38 46 45 03'), 0)

    def test_timer_contact_exchange(self) -> None:
        self.assertEqual(read_request('0085', 0), bytes.fromhex('02 20 20 20 30 30 38 35 44 33 03'))
        off = bytes.fromhex('06 20 20 20 30 30 38 35 30 30 30 30 31 33 03')
        on = bytes.fromhex('06 20 20 20 30 30 38 35 32 30 30 30 31 31 03')
        self.assertFalse(timer_state(parse_read_response(off, '0085', 0)))
        self.assertTrue(timer_state(parse_read_response(on, '0085', 0)))

    def test_legacy_coffee_discovery_settings_are_migrated(self) -> None:
        self.assertEqual(resolve_device_id(209, '', 'Fuji Royal(ACS)'), 212)

    def test_named_shinko_settings_are_migrated(self) -> None:
        self.assertEqual(resolve_device_id(209, 'Shinko ACS-13A (CMA)', ''), 212)

    def test_sr900_is_not_migrated_even_after_using_fuji_royal(self) -> None:
        self.assertEqual(resolve_device_id(209, 'SR900 BT/ET', 'Fuji Royal(ACS)'), 209)
        self.assertEqual(resolve_device_id(209, '', ''), 209)

    def test_current_shinko_and_bullet_ids_are_unchanged(self) -> None:
        for device_id in (83, 99, 176, 212):
            with self.subTest(device_id=device_id):
                self.assertEqual(resolve_device_id(device_id, '', 'Fuji Royal(ACS)'), device_id)
