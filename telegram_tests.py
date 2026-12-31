#!/usr/bin/env python3
"""
Unit Tests for Telegram Integration
Tests the Telegram notifier functionality and integration points.
"""

import unittest
import os
import tempfile
import requests
from unittest.mock import patch, MagicMock
from telegram_notifier import TelegramNotifier
import telegram_setup


class TestTelegramNotifier(unittest.TestCase):
    """Test cases for TelegramNotifier class"""

    def setUp(self):
        """ Set up test fixtures """
        self.test_bot_token = "CHANGE_ME"
        self.test_chat_id = "1234567890"
        self.notifier = TelegramNotifier()

    def test_initialization_disabled(self):
        """Test initialization with missing credentials"""
        with patch.dict(os.environ, {}, clear=True):
            notifier = TelegramNotifier()
        self.assertFalse(notifier.enabled)

    @patch('requests.post')
    def test_send_message_success(self, mock_post):
        """Test successful message sending"""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"ok": True, "result": {"message_id": 123}}
        mock_post.return_value = mock_response

        notifier = TelegramNotifier()
        notifier.bot_token = "CHANGE_ME"
        notifier.chat_id = "1234567890"
        notifier.enabled = True

        result = notifier.send_message("Test message")
        self.assertTrue(result)
        mock_post.assert_called_once()

    @patch('requests.post')
    def test_send_message_failure(self, mock_post):
        """Test failed message sending"""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.json.return_value = {"ok": False, "description": "Server error"}
        mock_post.return_value = mock_response

        notifier = TelegramNotifier()
        notifier.bot_token = self.test_bot_token
        notifier.chat_id = self.test_chat_id
        notifier.enabled = True

        result = notifier.send_message("Test message")
        self.assertFalse(result)

    @patch('requests.post')
    def test_send_message_timeout(self, mock_post):
        """Test message sending timeout"""
        mock_post.side_effect = requests.exceptions.Timeout()

        notifier = TelegramNotifier()
        notifier.bot_token = self.test_bot_token
        notifier.chat_id = self.test_chat_id
        notifier.enabled = True

        result = notifier.send_message("Test message")
        self.assertFalse(result)

    def test_sanitize_user_input(self):
        """Test user input sanitization"""
        notifier = TelegramNotifier()

        # Test HTML entities
        test_input = '<script>alert("XSS")</script>'
        self.assertEqual('&lt;script&gt;alert(&quot;XSS&quot;)&lt;/script&gt;', notifier._sanitize(test_input))

        # Test special characters
        test_input = "User &lt;data&gt;"
        self.assertEqual(
            'User &amp;lt;data&amp;gt;',
            notifier._sanitize(test_input)
        )

        # Test backslash attempt
        test_input = "User\\\"name"
        self.assertEqual('User\\&quot;name', notifier._sanitize(test_input))

    def test_format_login_notification(self):
        """Test successful login notification formatting"""
        notifier = TelegramNotifier()
        user_data = {
            "name": "John Doe",
            "email": "john@example.com",
            "phone": "+1234567890",
            "patient_code": "RWC-P00001",
            "role": "patient"
        }

        notification = notifier.format_login_notification(user_data)

        # Check for expected content
        self.assertIn("RWC-P00001", notification)
        self.assertIn("John Doe", notification)
        self.assertIn("+1234567890", notification)
        self.assertIn("john@example.com", notification)
        self.assertIn("PATIENT LOGIN", notification)
        self.assertIn(
            "&lt;patient&gt;",
            notifier.format_login_notification({
                **user_data,
                "name": "<patient>",
            })
        )

    def test_format_appointment_notification(self):
        """Test appointment notification formatting"""
        notifier = TelegramNotifier()
        appointment_data = {
            "patient_name": "Jane Smith",
            "patient_code": "RWC-P00002",
            "patient_email": "jane@example.com",
            "patient_phone": "+9876543210",
            "doctor_name": "Dr. Sridevi Madadi",
            "doctor_email": "sridevi@example.com",
            "appointment_type": "Online Video Consultation",
            "appointment_date": "2024-11-20",
            "time_slot": "10:00 AM",
            "price": 499,
            "status": "Requested"
        }

        notification = notifier.format_appointment_notification(appointment_data)

        # Check for expected content
        self.assertIn("RWC-P00002", notification)
        self.assertIn("Jane Smith", notification)
        self.assertIn("10:00 AM", notification)
        self.assertIn("Online Video Consultation", notification)
        self.assertIn("₹499", notification)
        self.assertIn("Requested", notification)

    def test_sanitize_with_none(self):
        """Test sanitization with None input"""
        notifier = TelegramNotifier()
        self.assertEqual("N/A", notifier._sanitize(None))

    def test_sanitize_with_numbers(self):
        """Test sanitization with numeric input"""
        notifier = TelegramNotifier()
        self.assertEqual("12345", notifier._sanitize(12345))
        self.assertEqual("123.45", notifier._sanitize(123.45))


class TestSecurity(unittest.TestCase):
    """Test cases for security features"""

    def test_secure_environment_loading(self):
        """Test that TelegramNotifier handles environment variables correctly"""
        # With valid credentials
        with patch.dict(os.environ, {'TELEGRAM_BOT_TOKEN': 'test_token', 'TELEGRAM_CHAT_ID': '12345'}):
            notifier = TelegramNotifier()
            self.assertTrue(notifier.enabled)

        # With invalid credentials
        with patch.dict(os.environ, {}, clear=True):
            notifier = TelegramNotifier()
            self.assertFalse(notifier.enabled)

    @patch('requests.post')
    def test_secure_error_handling(self, mock_post):
        """Test that errors are handled securely without exposing data"""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.json.return_value = {"ok": False, "description": "Internal Server Error"}
        mock_post.return_value = mock_response

        notifier = TelegramNotifier()
        notifier.bot_token = "CHANGE_ME"
        notifier.chat_id = "1234567890"
        notifier.enabled = True

        result = notifier.send_message("Sensitive Test")
        self.assertFalse(result)


class TestDataSecurity(unittest.TestCase):
    """Test cases for data protection and sanitization"""

    def test_html_entity_prevention(self):
        """Test prevention of HTML entity injection"""
        notifier = TelegramNotifier()

        malicious_input = '<img src=x onerror=alert(1)>'
        sanitized = notifier._sanitize(malicious_input)

        # Markup is escaped so Telegram renders it as text.
        self.assertNotIn('<', sanitized)
        self.assertNotIn('>', sanitized)
        self.assertIn('onerror', sanitized)

    def test_special_character_protection(self):
        """Test protection against special characters"""
        notifier = TelegramNotifier()

        special_chars = '<>&"'
        sanitized = notifier._sanitize(special_chars)

        # Characters should be escaped
        self.assertEqual('&lt;&gt;&amp;&quot;', sanitized)

    def test_excessive_data_protection(self):
        """Test protection against excessive data"""
        notifier = TelegramNotifier()

        # Long strings should be handled
        long_input = "a" * 10000
        result = notifier._sanitize(long_input)
        # Should still be a string
        self.assertEqual(type(result), str)

    def test_empty_input_handling(self):
        """Test handling of empty input"""
        notifier = TelegramNotifier()

        self.assertEqual("", notifier._sanitize(""))
        self.assertEqual("N/A", notifier._sanitize(None))


class TestTelegramSetup(unittest.TestCase):
    def test_create_env_file_updates_existing_credentials(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = os.path.join(temp_dir, ".env")
            setup_path = os.path.join(temp_dir, "telegram_setup.py")
            with open(env_path, "w") as env_file:
                env_file.write(
                    "APP_SETTING=preserved\n"
                    "TELEGRAM_BOT_TOKEN=old-token\n"
                    "TELEGRAM_CHAT_ID=12345\n"
                )

            with patch.object(telegram_setup, "__file__", setup_path):
                telegram_setup.create_env_file(
                    "123456789:ABCdef", "-1001234567890"
                )

            with open(env_path) as env_file:
                content = env_file.read()

            self.assertIn("APP_SETTING=preserved", content)
            self.assertIn("TELEGRAM_BOT_TOKEN=123456789:ABCdef", content)
            self.assertIn("TELEGRAM_CHAT_ID=-1001234567890", content)
            self.assertEqual(1, content.count("TELEGRAM_BOT_TOKEN="))
            self.assertEqual(1, content.count("TELEGRAM_CHAT_ID="))


def run_tests():
    """Run all unit tests"""
    print("\n" + "=" * 70)
    print("Running Telegram Integration Unit Tests")
    print("=" * 70 + "\n")

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    suite.addTests(loader.loadTestsFromTestCase(TestTelegramNotifier))
    suite.addTests(loader.loadTestsFromTestCase(TestSecurity))
    suite.addTests(loader.loadTestsFromTestCase(TestDataSecurity))
    suite.addTests(loader.loadTestsFromTestCase(TestTelegramSetup))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("\n" + "=" * 70)
    print("Test Results Summary")
    print("=" * 70)
    print(f"Tests run: {result.testsRun}")
    print(f"Successes: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")
    print("=" * 70 + "\n")

    return result.wasSuccessful()


if __name__ == '__main__':
    try:
        success = run_tests()
        exit(0 if success else 1)
    except Exception as e:
        print(f"\n✗ Error running tests: {str(e)}")
        import traceback
        traceback.print_exc()
        exit(1)