import os
import logging
from datetime import datetime
import requests
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

class TelegramNotifier:
    def __init__(self):
        self.bot_token = os.environ.get('TELEGRAM_BOT_TOKEN')
        self.chat_id = os.environ.get('TELEGRAM_CHAT_ID')
        self.base_url = "https://api.telegram.org/bot"
        
        if not self.bot_token or not self.chat_id:
            logger.warning("Telegram bot credentials not configured. Telegram notifications will be disabled.")
            self.enabled = False
        else:
            self.enabled = True

    def send_message(self, message: str) -> bool:
        """Send a text message to the owner's Telegram chat."""
        if not self.enabled:
            return False

        try:
            url = f"{self.base_url}{self.bot_token}/sendMessage"
            data = {
                "chat_id": self.chat_id,
                "text": message,
                "parse_mode": "HTML"
            }

            response = requests.post(url, json=data, timeout=10)
            response.raise_for_status()

            result = response.json()
            if result.get("ok"):
                logger.info("Telegram message sent successfully")
                return True
            else:
                logger.error(f"Telegram API error: {result.get('description')}")
                return False

        except requests.exceptions.RequestException as e:
            logger.error(
                "Failed to send Telegram message (%s)",
                type(e).__name__
            )
            return False

    def format_login_notification(self, user_data: dict) -> str:
        """Format a successful user login notification."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        message = f"""
<b>👤 PATIENT LOGIN</b>

📍 <b>Time:</b> {timestamp}

👤 <b>User Details:</b>
   • Name: {self._sanitize(user_data.get('name', 'N/A'))}
   • Email: {self._sanitize(user_data.get('email', 'N/A'))}
   • Phone: {self._sanitize(user_data.get('phone', 'N/A'))}
   • Patient Code: {self._sanitize(user_data.get('patient_code', 'N/A'))}
   • Role: {self._sanitize(user_data.get('role', 'N/A'))}
"""
        return message.strip()

    def format_appointment_notification(self, appointment_Dict: dict) -> str:
        """Format new appointment notification."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        doctor_name = appointment_Dict.get('doctor_name') or "Clinic Doctor"
        doctor_email = appointment_Dict.get('doctor_email') or "Not specified"
        consultation_type = appointment_Dict.get('appointment_type', 'Not specified')

        message = f"""
<b>📅 NEW APPOINTMENT BOOKED</b>

📍 <b>Time:</b> {timestamp}

<b>Patient Information:</b>
   • Name: {self._sanitize(appointment_Dict.get('patient_name', 'N/A'))}
   • Patient Code: {self._sanitize(appointment_Dict.get('patient_code', 'N/A'))}
   • Email: {self._sanitize(appointment_Dict.get('patient_email', 'N/A'))}
   • Phone: {self._sanitize(appointment_Dict.get('patient_phone', 'N/A'))}

<b>Appointment Details:</b>
   • Consultation Type: {self._sanitize(consultation_type)}
   • Date: {self._sanitize(appointment_Dict.get('appointment_date', 'N/A'))}
   • Time: {self._sanitize(appointment_Dict.get('time_slot', 'N/A'))}
   • Doctor: {self._sanitize(doctor_name)}
   • Doctor Email: {self._sanitize(doctor_email)}
   • Amount: ₹{self._sanitize(appointment_Dict.get('price', 0))}
   • Status: {self._sanitize(appointment_Dict.get('status', 'Pending'))}
"""
        return message.strip()

    def _sanitize(self, text: object) -> str:
        """Sanitize text to prevent HTML injection in Telegram messages."""
        if text is None:
            return "N/A"

        if isinstance(text, (int, float)):
            return str(text)

        text_str = str(text)

        html_entities = {
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#39;'
        }

        for char, entity in html_entities.items():
            text_str = text_str.replace(char, entity)

        return text_str

telegram = TelegramNotifier()