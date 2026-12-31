#!/usr/bin/env python3
"""
Quick verification script for Telegram integration setup.
Tests the basic functionality and configuration.
"""

import os
import re
import sys

def verify_telegram_setup():
    """Verify Telegram integration configuration"""
    print("\n" + "=" * 60)
    print("TELEGRAM INTEGRATION VERIFICATION")
    print("=" * 60 + "\n")

    dotenv_path = os.path.join(os.path.dirname(__file__), '.env')

    if not os.path.exists(dotenv_path):
        print("❌ .env file not found!")
        print("\nIf you just created this file, make sure to fill in your configuration:")
        print(f"   File location: {dotenv_path}")
        return False

    try:
        from dotenv import load_dotenv
        load_dotenv(dotenv_path)
    except Exception as e:
        print(f"❌ Error loading .env file ({type(e).__name__})")
        return False

    bot_token = os.environ.get('TELEGRAM_BOT_TOKEN')
    chat_id = os.environ.get('TELEGRAM_CHAT_ID')

    issues = []

    print("Configuration Check")
    print("-" * 60)

    if not bot_token:
        issues.append("TELEGRAM_BOT_TOKEN not configured")
        print("❌ TELEGRAM_BOT_TOKEN: Not configured")
    else:
        if re.fullmatch(r"\d+:[A-Za-z0-9_-]+", bot_token):
            print("✓ TELEGRAM_BOT_TOKEN: Configured")
        else:
            issues.append("TELEGRAM_BOT_TOKEN has an invalid format")
            print("✗ TELEGRAM_BOT_TOKEN: Invalid format")

    if not chat_id:
        issues.append("TELEGRAM_CHAT_ID not configured")
        print("❌ TELEGRAM_CHAT_ID: Not configured")
    else:
        if re.fullmatch(r"-?\d+", chat_id):
            print("✓ TELEGRAM_CHAT_ID: Configured")
        else:
            issues.append("TELEGRAM_CHAT_ID should be a numeric Telegram chat ID")
            print("✗ TELEGRAM_CHAT_ID: Invalid format")

    print("\nModule Status")
    print("-" * 60)

    try:
        from telegram_notifier import telegram as telegram_module

        if telegram_module.enabled:
            print("✓ Telegram module: Enabled and ready")
        else:
            issues.append("Telegram module is disabled")
            print("❌ Telegram module: Disabled")

    except ImportError as e:
        print(f"❌ Error importing Telegram module ({type(e).__name__})")
        print("\nPlease install dependencies:")
        print("  pip install -r requirements.txt")
        return False
    except Exception as e:
        print(f"❌ Error loading Telegram module ({type(e).__name__})")
        return False

    print("\n" + "=" * 60)

    if issues:
        print("⚠ ISSUES DETECTED")
        print("=" * 60)
        for issue in issues:
            print(f"  • {issue}")
        print("\nTo fix, update your .env file with proper bot token and chat ID")
        print("See TELEGRAM_SETUP.md for detailed instructions")
        return False
    else:
        print("✅ ALL SYSTEMS OPERATIONAL")
        print("=" * 60)
        print("\nSetup verified successfully!")
        print("\nNext steps:")
        print("1. Test by restarting your Flask application")
        print("2. Sign in (check your Telegram group)")
        print("3. Book a video consultation (check your Telegram group)")
        print("\nIf you don't see notifications, verify:")
        print("  • You've sent a message to your bot")
        print("  • Your chat ID is correct")
        print("  • Your bot token is valid")
        print("  • Your .env file is in the correct location")
        return True


def quick_telegram_test():
    """Test basic Telegram functionality"""
    print("\n" + "=" * 60)
    print("QUICK TELEGRAM FUNCTIONALITY TEST")
    print("=" * 60 + "\n")

    try:
        import requests

        bot_token = os.environ.get('TELEGRAM_BOT_TOKEN')
        chat_id = os.environ.get('TELEGRAM_CHAT_ID')

        if not bot_token or not chat_id:
            print("❌ Cannot test Telegram without both credentials")
            return False

        # Test bot token is valid
        url = f"https://api.telegram.org/bot{bot_token}/getMe"
        response = requests.get(url, timeout=5)

        if response.status_code == 200:
            data = response.json()
            if data.get("ok"):
                bot_info = data["result"]
                print(f"✓ Bot verification: Success")
                print(f"  Name: {bot_info.get('first_name')}")
                print(f"  Username: @{bot_info.get('username')}")
                return True
            else:
                print(f"❌ Bot verification: {data.get('description')}")
                return False
        else:
            print(f"❌ Bot verification: HTTP {response.status_code}")
            return False

    except Exception as e:
        print(f"❌ Test failed: {type(e).__name__}")
        return False


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == '--test':
        success = quick_telegram_test()
    else:
        success = verify_telegram_setup()
        if success:
            print("\nRunning Telegram functionality test...")
            quick_telegram_test()

    sys.exit(0 if success else 1)