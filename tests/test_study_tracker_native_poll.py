"""Static regression tests for the Study Tracker's native Telegram poll flow."""
from pathlib import Path
import ast
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "app" / "handlers" / "study_tracker.py"


class StudyTrackerNativePollTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)
        cls.functions = {
            node.name: node for node in ast.walk(cls.tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

    def test_native_poll_uses_telegram_correct_option_id_parameter(self):
        function = self.functions["_send_native_poll_question"]
        calls = [
            node for node in ast.walk(function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "send_poll"
        ]
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].keywords)
        self.assertIsNone(calls[0].keywords[0].arg)  # kwargs are passed as **kwargs
        kwargs_dicts = [
            node for node in ast.walk(function)
            if isinstance(node, ast.Dict)
            and any(isinstance(key, ast.Constant) and key.value == "correct_option_id" for key in node.keys)
        ]
        self.assertTrue(kwargs_dicts)
        keys = {key.value for key in kwargs_dicts[0].keys if isinstance(key, ast.Constant)}
        self.assertIn("correct_option_id", keys)
        self.assertNotIn("correct_option_ids", keys)

    def test_active_poll_session_has_persistent_storage_helpers(self):
        self.assertIn("CREATE TABLE IF NOT EXISTS tracker_active_poll_sessions", self.source)
        for name in ("_save_poll_session", "_load_poll_session", "_delete_poll_session", "_restore_poll_session"):
            self.assertIn(name, self.functions)

    def test_poll_answer_handler_can_restore_after_restart(self):
        function = self.functions["_poll_answer_update"]
        calls = [
            node for node in ast.walk(function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_restore_poll_session"
        ]
        self.assertTrue(calls, "poll answer handler must restore the active session")

    def test_resume_and_finish_controls_exist(self):
        self.assertIn('study:poll:resume', self.source)
        self.assertIn('study:poll:finish', self.source)
        self.assertIn('study:poll:cancel', self.source)


    def test_native_practice_shows_progress_and_auto_advances(self):
        sender = self.functions["_send_native_poll_question"]
        sender_source = ast.get_source_segment(self.source, sender)
        self.assertIn("Q{idx + 1}/{len(quiz['questions'])}", sender_source)
        self.assertIn("_schedule_native_poll_auto_advance", self.source)
        self.assertIn("asyncio.sleep(4)", self.source)
        self.assertIn("_finish_native_poll_quiz(None, context, user_override=student)", self.source)

    def test_explanation_has_no_manual_next_or_previous_buttons(self):
        function = self.functions["_send_poll_explanation"]
        function_source = ast.get_source_segment(self.source, function)
        self.assertNotIn("NEXT QUESTION", function_source)
        self.assertNotIn("PREVIOUS", function_source)
        self.assertIn("_schedule_native_poll_auto_advance", function_source)

    def test_poll_navigation_does_not_delete_old_question_messages(self):
        function = self.functions["_poll_navigate"]
        calls = [node for node in ast.walk(function) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Attribute) and node.func.attr == "delete_message"]
        self.assertEqual(calls, [])


    def test_native_poll_does_not_embed_explanation_or_hint(self):
        function = self.functions["_send_native_poll_question"]
        function_source = ast.get_source_segment(self.source, function)
        self.assertNotIn('"explanation"', function_source)

    def test_explanation_is_sent_as_separate_text_message_with_full_answer(self):
        function = self.functions["_send_poll_explanation"]
        function_source = ast.get_source_segment(self.source, function)
        self.assertIn("context.bot.send_message", function_source)
        self.assertIn("💡 <b>Explanation</b>", function_source)
        self.assertIn("correct_option_text", function_source)
        self.assertIn("Answer:", function_source)

    def test_pdf_uses_script_aware_unicode_markup(self):
        self.assertIn("register_pdf_fallback_fonts", self.source)
        self.assertIn("unicode_paragraph_markup", self.source)

    def test_unicode_markup_escapes_html_and_selects_script_font(self):
        from app.services.pdf_unicode_support import unicode_paragraph_markup
        markup = unicode_paragraph_markup("English <safe> हिंदी", {
            "default": "Helvetica", "devanagari": "ElishaTestDevanagari"
        })
        self.assertIn("&lt;safe&gt;", markup)
        self.assertIn('font name="ElishaTestDevanagari"', markup)


if __name__ == "__main__":
    unittest.main()
