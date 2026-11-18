import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import audit_final_selection as audit
import raspberry_pi_review_reservation as reservation
import tutoring_reuse


class DeviceStudyReservation(unittest.TestCase):
    def test_only_combined_future_audit_adds_the_registered_source_block(self):
        known = tutoring_reuse.reserved_rows()
        both = {"pre_cap_line_wrap":{"verified":True}, "pre_cap_locality":{"verified":True}}
        extra = reservation.reserved_rows()
        self.assertEqual(len(extra),32)
        self.assertEqual(audit.additional_final_reservations({}),set())
        self.assertEqual(audit.additional_final_reservations({"pre_cap_line_wrap":True}),set())
        self.assertEqual(audit.additional_final_reservations({"pre_cap_locality":True}),known)
        self.assertEqual(audit.additional_final_reservations(both),known | extra)
        self.assertTrue(extra.isdisjoint(known))
        self.assertEqual(hashlib.sha256(reservation.PATH.read_bytes()).hexdigest(),reservation.SHA256)

    def test_receipt_rejects_even_a_single_unregistered_byte(self):
        with tempfile.TemporaryDirectory() as temporary:
            altered = Path(temporary)/"reservation.json"
            altered.write_bytes(reservation.PATH.read_bytes()+b" ")
            with patch.object(reservation,"PATH",altered), self.assertRaises(ValueError):
                reservation.reserved_rows()
