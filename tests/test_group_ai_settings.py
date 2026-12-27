import unittest
from unittest.mock import patch

from app.services import group_ai_settings


class GroupAISettingsTests(unittest.TestCase):
    def test_legacy_boolean_setting_is_preserved(self):
        with patch.object(group_ai_settings, "_load", return_value={"-1001": True}):
            self.assertTrue(group_ai_settings.is_group_ai_enabled(-1001))

    def test_voice_true_does_not_enable_text_ai(self):
        legacy = {"-1001": {"text": False, "voice": True}}
        with patch.object(group_ai_settings, "_load", return_value=legacy):
            self.assertFalse(group_ai_settings.is_group_ai_enabled(-1001))

    def test_legacy_text_true_is_preserved(self):
        legacy = {"-1001": {"text": True, "voice": False}}
        with patch.object(group_ai_settings, "_load", return_value=legacy):
            self.assertTrue(group_ai_settings.is_group_ai_enabled(-1001))

    def test_legacy_multiple_style_flags_resolve_to_ultraflirt_priority(self):
        legacy = {
            "-1001": {
                "text": True,
                "groupchatty": True,
                "roastmode": True,
                "flirtmode": True,
                "ultraflirtmode": True,
            }
        }
        with patch.object(group_ai_settings, "_load", return_value=legacy):
            modes = group_ai_settings.get_group_ai_modes(-1001)
        self.assertTrue(modes["ultraflirtmode"])
        self.assertFalse(modes["flirtmode"])
        self.assertFalse(modes["roastmode"])
        self.assertFalse(modes["groupchatty"])

    def test_enabling_one_personality_mode_disables_the_other_styles(self):
        data = {
            "-1001": {
                "text": True,
                "groupchatty": True,
                "roastmode": True,
                "flirtmode": False,
                "ultraflirtmode": False,
                "jumpin": True,
            }
        }
        with patch.object(group_ai_settings, "_load", return_value=data), patch.object(
            group_ai_settings, "_save"
        ) as save:
            result = group_ai_settings.set_group_ai_mode(-1001, "ultraflirtmode", True)

        saved = save.call_args.args[0]["-1001"]
        self.assertTrue(saved["ultraflirtmode"])
        self.assertFalse(saved["groupchatty"])
        self.assertFalse(saved["roastmode"])
        self.assertFalse(saved["flirtmode"])
        self.assertTrue(saved["jumpin"])
        self.assertTrue(result["ultraflirtmode"])

    def test_disabling_active_style_does_not_reactivate_legacy_styles(self):
        data = {
            "-1001": {
                "text": True,
                "ultraflirtmode": True,
                "flirtmode": True,
                "roastmode": True,
            }
        }
        with patch.object(group_ai_settings, "_load", return_value=data), patch.object(
            group_ai_settings, "_save"
        ) as save:
            group_ai_settings.set_group_ai_mode(-1001, "ultraflirtmode", False)
        saved = save.call_args.args[0]["-1001"]
        self.assertFalse(saved["ultraflirtmode"])
        self.assertFalse(saved["flirtmode"])
        self.assertFalse(saved["roastmode"])
        self.assertFalse(saved["groupchatty"])

    def test_setter_writes_text_only_and_keeps_json_storage(self):
        data = {}
        with patch.object(group_ai_settings, "_load", return_value=data), patch.object(
            group_ai_settings, "_save"
        ) as save:
            group_ai_settings.set_group_ai_enabled(-1001, True)
        save.assert_called_once_with({"-1001": {"text": True}})


if __name__ == "__main__":
    unittest.main()
