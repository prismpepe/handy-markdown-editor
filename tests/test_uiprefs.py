import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import uiprefs


def test_side_width_is_kept_only_when_in_range():
    assert uiprefs.clean_prefs({"side_width": 400}) == {"side_width": 400}
    assert uiprefs.clean_prefs({"side_width": 400.4}) == {"side_width": 400}
    assert uiprefs.clean_prefs({"side_width": 0}) == {"side_width": 0}                # 既定の幅へ戻す
    for bad in (-5, 50, 5000, True, "300", None, float("nan")):
        assert "side_width" not in uiprefs.clean_prefs({"side_width": bad})
