# Update notes (v8)

## New look for doctors and patients
- Sidebar, stat cards, "Today's consultations" table with status, Meeting link and a row menu, as in your screenshots. Light and dark mode follow the device.
- On phones: top bar with menu, logo and profile photo, and a slide-out menu.
- Doctor stats: Today's consultations, Active patients (last 90 days), Pending follow-ups (seen 14+ days ago, nothing booked), Unread messages.
- Patient stats: Today's consultations, My doctors, Upcoming, Unread messages.
- Row menu (doctor): Accept, Mark payment received, Create Meet link, Message, Patient record, Decline. Patient: Join, Message, Upload reports.
- Older pages (appointments, records, availability, hub, reports) keep their content but now use the same frame and colours.

## Messages
- Conversation list with last message, time and unread count; live chat (no page reload); works on phones.
- Doctors and patients can message each other once they share a booking.

## Edit profile (doctor and patient)
- Photo upload with preview (cropped square, checked to be a real image), name, phone, date of birth (required), gender, address.
- Doctors also: specialization, qualification, experience, clinic address, about, optional personal Meet link, change password.
- Errors appear next to the field and your typed values are kept.

## Google Meet
- A new Meet link is created automatically when a video appointment is accepted and paid, and invites go to both emails.
- Needs one-time setup: see GOOGLE_MEET_SETUP.md, then `python get_google_token.py`.

## Upgrade
Run `pip install -r requirements.txt` (adds pillow), then start the app. New tables are added to clinic.db automatically; existing data is kept.
