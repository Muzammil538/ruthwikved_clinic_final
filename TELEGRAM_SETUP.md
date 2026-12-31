# Telegram Integration for Ruthwikved Clinic

## Overview
This project sends Telegram notifications when a patient successfully logs in and when a patient books an online video consultation.

## Features
- 👤 **Patient Login Notifications**: After a successful patient login, you receive:
  - Patient name and email
  - Phone number
  - Patient code, when available
  - Login timestamp

- 📅 **Video Consultation Booking Notifications**: When a patient books an online video consultation, you receive:
  - Patient information (name, contact details)
  - Appointment details (type, date, time)
  - Doctor assigned
  - Consultation fee
  - Status

## Security Features
- ✅ All sensitive data is handled securely
- ✅ API tokens stored in environment variables only
- ✅ No sensitive information is logged
- ✅ Automatic HTML entity sanitization
- ✅ Protected error handling to prevent information leakage
- ✅ Graceful fallback if Telegram is not configured

## Setup Instructions

### 1. Create a Telegram Bot

1. Open Telegram and search for [BotFather](https://t.me/BotFather)
2. Send the command `/newbot`
3. Add the bot to the Telegram group that should receive notifications
4. Follow the instructions to create your bot
5. BotFather will give you a bot token (format: `123456789:ABCdef...`)
6. Send a message in the group so Telegram exposes the group chat ID

### 2. Get Your Chat ID

1. Send a message in the group containing your bot
2. Open this URL in your browser (replace TOKEN with your bot token):
   ```
   https://api.telegram.org/bot<TOKEN>/getUpdates
   ```
3. Look for the group's `"id"` value in the message's `"chat"` object
4. Use the complete chat ID (group IDs are often negative, such as `-100...`)

### 3. Configure Environment Variables

Create or update `.env` in the project directory:

```dotenv
TELEGRAM_BOT_TOKEN=123456789:ABCdef...  # Your bot token
TELEGRAM_CHAT_ID=-1001234567890        # Your group chat ID
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Run the Application

```bash
python app.py
```

## Testing the Integration

1. Sign in with a user account (check the group for the login notification)
2. Book an online video consultation (check the group for the booking notification)

## Configuration Checklist

- [ ] Created and configured a Telegram bot via BotFather
- [ ] Obtained your chat ID from getUpdates
- [ ] Added `TELEGRAM_BOT_TOKEN` to `.env` file
- [ ] Added `TELEGRAM_CHAT_ID` to `.env` file
- [ ] Installed dependencies with `pip install -r requirements.txt`
- [ ] Tested login and video consultation booking notifications

## Troubleshooting

### Telegram notifications not working?

1. Check that both `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set in `.env`
2. Verify the bot token uses the `digits:token` format (do not include `/bot`)
3. Ensure the group chat ID is correct, including its leading minus sign
4. Check the application logs for error messages
5. Make sure you have sent a message in the group after adding the bot

### Access Denied from Bot?

1. Ask BotFather for `usernames` for your bot (@your_bot_name)
2. Make sure you're searching for and using the exact bot name

### Not receiving notifications?

1. Verify your chat ID is correct
2. Check that you've successfully messaged the bot (it should appear in getUpdates)
3. Make sure there are no firewall restrictions preventing Telegram API access
4. Ensure your API token hasn't been revoked

## API Reference

### Telegram Bot API Token
Format: `CHANGE_ME` (without `/bot`)

### Telegram Chat ID
Format: A numeric Telegram chat ID (group IDs are typically negative)

## Compliance & Privacy

- All patient data is sanitized before sending to Telegram
- No personally identifiable information (PII) is logged
- Telegram messages contain only necessary appointment information
- The notification system can be disabled by removing environment variables

## File Structure

```
ruthwikved_clinic/
├── app.py                      # Main Flask application
├── telegram_notifier.py        # Telegram integration module
├── .env                        # Environment configuration
├── .env.example                 # Environment template
└── requirements.txt           # Python dependencies
```

## Support

If you encounter any issues with the Telegram integration:
1. Check the troubleshooting section above
2. Review the application logs for detailed error messages
3. Verify your configuration matches the setup instructions
4. Contact technical support for further assistance