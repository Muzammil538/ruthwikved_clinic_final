#!/usr/bin/env python3
"""
Telegram Integration Setup Assistant
This script helps users set up Telegram notifications for their clinic.
"""

import os
import re
import requests

def create_new_bot():
    """
    Interact with BotFather to create a new Telegram bot.
    """
    # We can't automate this directly without user interaction,
    # so we'll guide the user through the process
    print("\n" + "=" * 60)
    print("TELEGRAM BOT SETUP ASSISTANT")
    print("=" * 60 + "\n")

    print("Step 1: Creating a Telegram Bot")
    print("-" * 60)
    print("Please follow these steps:\n")
    print("1. Open Telegram and search for @BotFather")
    print("2. Send the command: /newbot")
    print("3. Give your bot a name (e.g., 'Ruthwikved Clinic Bot')")
    print("4. Give it a username (e.g., 'RuthwikvedClinicBot')")
    print("5. Copy the bot token from the response")
    print("6. Add the bot to your owner group and send a message there\n")

    while True:
        bot_token = input("Paste your Telegram bot token: ").strip()

        if re.fullmatch(r"\d+:[A-Za-z0-9_-]+", bot_token):
            try:
                url = f"https://api.telegram.org/bot{bot_token}/getMe"
                response = requests.get(url, timeout=5)

                if response.status_code == 200:
                    data = response.json()
                    if data.get("ok"):
                        bot_info = data["result"]
                        print(f"\n✓ Bot created successfully!")
                        print(f"  Bot Name: {bot_info.get('first_name')}")
                        print(f"  Bot Username: @{bot_info.get('username')}")
                        return bot_token
                    else:
                        print(f"\n✗ Error: {data.get('description')}")
                else:
                    print(f"\n✗ Invalid bot token")
            except Exception as e:
                print(f"\n✗ Error: {type(e).__name__}")
        else:
            print("Please enter a valid bot token")

def get_chat_id(bot_token):
    """
    Get the user's chat ID for the bot.
    """
    print("\n" + "-" * 60)
    print("Step 2: Getting Your Chat ID")
    print("-" * 60)
    print("Please follow these steps:\n")
    print("1. Add your bot to the group that should receive alerts")
    print("2. Send a message in that group")
    print("3. Find the group's chat ID in the bot's getUpdates response\n")

    while True:
        chat_id = input(
            "Enter the numeric chat ID (group IDs may be negative): "
        ).strip()

        if re.fullmatch(r"-?\d+", chat_id):
            try:
                # Test the chat ID with the bot
                url = f"https://api.telegram.org/bot{bot_token}/getUpdates"
                response = requests.get(url, timeout=10)
                data = response.json()

                if data.get("ok"):
                    updates = data.get("result", [])
                    if not updates:
                        print("\n⚠ Warning: No updates found. Make sure you have messaged the bot!")

                    # One of the updates should contain your chat ID
                    chat_id_found = False
                    for update in updates:
                        message = update.get("message")
                        if message:
                            user_chat_id = str(message.get("chat", {}).get("id"))
                            if chat_id == user_chat_id:
                                chat_id_found = True
                                break

                    if chat_id_found:
                        print(f"\n✓ Chat ID verified: {chat_id}")
                    else:
                        print(f"\n⚠ Chat ID {chat_id} not found in recent messages")
                        print("Make sure you've messaged the bot and try again.")

                    if chat_id_found or len(chat_id) > 5:
                        return chat_id
                else:
                    print(f"\n✗ Error: {data.get('description')}")
            except Exception as e:
                print(f"\n✗ Error: {type(e).__name__}")
        else:
            print("Please enter a valid numeric chat ID")

def create_env_file(bot_token, chat_id):
    """
    Create or update the .env file with Telegram credentials.
    """
    print("\n" + "-" * 60)
    print("Step 3: Configuring Environment File")
    print("-" * 60)

    dotenv_path = os.path.join(os.path.dirname(__file__), '.env')
    current_content = ""

    if os.path.exists(dotenv_path):
        print(f"Updating existing .env file at: {dotenv_path}")
        with open(dotenv_path, 'r') as f:
            current_content = f.read()
    else:
        print(f"Creating new .env file at: {dotenv_path}")

    settings = {
        "TELEGRAM_BOT_TOKEN": bot_token,
        "TELEGRAM_CHAT_ID": chat_id,
    }
    lines = current_content.splitlines()
    for key, value in settings.items():
        matching_lines = [
            index for index, line in enumerate(lines)
            if line.startswith(f"{key}=")
        ]
        if matching_lines:
            for index in matching_lines:
                lines[index] = f"{key}={value}"
        else:
            lines.append(f"{key}={value}")
    new_content = "\n".join(lines) + "\n"

    # Write back to file
    with open(dotenv_path, 'w') as f:
        f.write(new_content)

    print("✓ Configuration saved to .env file")

def verify_setup():
    """
    Verify that the Telegram integration is configured correctly.
    """
    dotenv_path = os.path.join(os.path.dirname(__file__), '.env')

    if not os.path.exists(dotenv_path):
        print("\n✗ .env file not found!")
        return False

    from dotenv import load_dotenv
    load_dotenv(dotenv_path)

    bot_token = os.environ.get('TELEGRAM_BOT_TOKEN')
    chat_id = os.environ.get('TELEGRAM_CHAT_ID')

    issues = []

    if not bot_token:
        issues.append("TELEGRAM_BOT_TOKEN not configured")
    elif not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", bot_token):
        issues.append("TELEGRAM_BOT_TOKEN seems invalid")

    if not chat_id:
        issues.append("TELEGRAM_CHAT_ID not configured")
    elif not re.fullmatch(r"-?\d+", chat_id):
        issues.append("TELEGRAM_CHAT_ID should be a numeric Telegram chat ID")

    if issues:
        print("\n" + "=" * 60)
        print("SETUP ISSUES FOUND")
        print("=" * 60)
        for issue in issues:
            print(f"  ✗ {issue}")
        return False
    else:
        print("\n" + "=" * 60)
        print("✓ TELEGRAM INTEGRATION IS PROPERLY CONFIGURED")
        print("=" * 60)
        print(f"\nConfiguration verified successfully:")
        print("  Bot Token: configured")
        print("  Chat ID: configured")
        return True

def main():
    """
    Main setup assistant function.
    """
    import argparse

    parser = argparse.ArgumentParser(description='Telegram Integration Setup Assistant')
    parser.add_argument('--verify', action='store_true', help='Verify current configuration')
    args = parser.parse_args()

    if args.verify:
        success = verify_setup()
        exit(0 if success else 1)

    print("\n" + "=" * 70)
    print("🎯 TELEGRAM INTEGRATION SETUP FOR RUTHWIKVED CLINIC")
    print("=" * 70)

    # Check if already setup
    if verify_setup():
        print("\nYour Telegram integration is already configured!")
        choice = input("\nDo you want to re-configure? (y/n): ").strip().lower()
        if choice != 'y':
            print("\nSetup completed. To test Telegram notifications:")
            print("1. Sign in to your clinic account")
            print("2. Book a video consultation")
            print("3. Check your Telegram for notifications")
            return

    print("\nThis assistant will help you set up Telegram notifications")
    print("to receive alerts for user logins and video consultation bookings.\n")

    # Create new bot
    bot_token = create_new_bot()

    # Get chat ID
    chat_id = get_chat_id(bot_token)

    # Create/update .env file
    create_env_file(bot_token, chat_id)

    print("\n" + "=" * 70)
    print("✅ SETUP COMPLETED SUCCESSFULLY!")
    print("=" * 70)
    print("\nNext steps:")
    print("1. Restart your Flask application: python app.py")
    print("2. Test by signing in or booking a video consultation")
    print("3. Check your Telegram for notifications")
    print("\nFor more information, see TELEGRAM_SETUP.md")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nSetup cancelled by user.")
    except Exception as e:
        print(f"\n✗ Error: {str(e)}")
        print("Please check your input and try again.")