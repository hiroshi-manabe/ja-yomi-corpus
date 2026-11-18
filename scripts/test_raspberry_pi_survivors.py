import unittest
from types import SimpleNamespace

import raspberry_pi_survivors as study


class DeviceEvidence(unittest.TestCase):
    def test_device_in_neighbor_and_action_in_center(self):
        window = [SimpleNamespace(text=t) for t in ("ラズパイを用意する。","電源を接続する。")]
        self.assertEqual(study.center_evidence(window[1].text,window),(False,True,True))
        self.assertEqual(study.center_evidence(window[0].text,window),(True,True,False))

    def test_release_name_can_alone_trigger_the_two_lexicons(self):
        t = "Raspbianでした。"
        self.assertEqual(study.center_evidence(t,[SimpleNamespace(text=t)]),(True,True,True))

    def test_wider_search_cannot_display_unreserved_sources(self):
        with self.assertRaisesRegex(ValueError,"aggregate"):
            study.run(None,show=True,url_shortlist=True)
