# NeuralX 2027 – 24 Hours Hackathon Platform

Flask + Supabase Postgres + Supabase Storage + Google OAuth + Gmail SMTP.

## Included
- Google sign-in through Supabase Auth
- Team registration (2–4 members), unique team code, confirmation email
- Problem statement selection
- PPT/PDF first-round upload
- Shortlist / non-shortlist email notifications
- ₹400/team payment screenshot + UTR submission
- Admin-only private dashboard, team review, signed file links, payment verification, attendance
- Dashboard statistics and bulk email to all / shortlisted / selected teams

## 1. Create Supabase project
1. Create a project at https://supabase.com/dashboard.
2. Open SQL Editor and run `supabase/schema.sql`.
3. Open Storage > New bucket. Name it exactly `neuralx-files`. Keep it **Private**.
4. Project Settings > API: copy Project URL, publishable (or anon) key, and service_role key.
5. Put URL and publishable/anon key in `static/js/config.js`.
6. Put URL and service_role key in `.env`. Never put service_role key in frontend files or GitHub.

The application accesses database and storage through its Flask server using the service-role key. Keep that key secret. Do not create public bucket policies.

## 2. Configure Google sign-in
1. In Google Cloud Console create/select a project.
2. Configure Google Auth Platform consent screen / audience.
3. Create OAuth Client ID > Web application.
4. Add Authorized JavaScript origin: `http://localhost:5000`.
5. In Supabase Dashboard > Authentication > Providers > Google, enable Google and paste the Google Client ID and Client Secret.
6. Copy the Supabase callback URL shown in that provider configuration and add it to the Google OAuth client's Authorized redirect URIs.
7. In Supabase Authentication > URL Configuration set Site URL to `http://localhost:5000` and add `http://localhost:5000/**` to allowed redirect URLs (or the exact redirect URL if the dashboard requests it).
8. For deployment, add your production domain to Google origins, Supabase Site URL and allowed redirect URLs.

## 3. Configure Gmail sending
1. Use a dedicated organizer Gmail account.
2. Enable 2-Step Verification on that Google account.
3. Create an App Password in Google Account security settings (if the account is eligible).
4. Copy the generated 16-character password into `SMTP_APP_PASSWORD` in `.env`; do not use your normal Gmail password.
5. The sender is `SMTP_EMAIL`. All confirmation and notification emails are sent from this account.

This uses Gmail SMTP for organizer-originated email. It does not request permission to read the organizer's Gmail inbox.

## 4. Configure admins and environment
1. Copy `.env.example` to `.env`.
2. Fill in Supabase URL, service role key, Flask secret, SMTP account and app password.
3. Set `ADMIN_EMAILS` to the exact Google sign-in email addresses of organizers, comma-separated.
4. Edit the example problem statements in Supabase table `problem_statements` before registration opens.
5. Update the QR/payment instructions in `templates/participant.html` / participant UI before enabling payment collection. The sample code intentionally does not embed a fake QR code.

## 5. Run locally (VS Code / Windows)
```powershell
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# Edit .env and static/js/config.js
python app.py
```
Open:
- Public home: http://127.0.0.1:5000/
- Participant portal: http://127.0.0.1:5000/participant
- Private admin URL: http://127.0.0.1:5000/admin

The admin URL is not linked in the public navigation. The backend independently checks the signed-in email against `ADMIN_EMAILS`; hiding a URL is not treated as security.

## Important launch checklist
- Replace example problem statements and upload the official PPT template/QR instructions.
- Decide if the team leader must be one of the 2–4 members (current form assumes the Google account owner is the leader contact, and member 1 is the team leader).
- Confirm the payment UPI/QR details and amount with organizers.
- Test emails, OAuth redirects, file uploads and admin permissions with test accounts.
- Deploy Flask on a host with HTTPS and set production OAuth redirect URLs.
- Add rate limiting, audit logs, background email queue/retries and database transactions before a high-volume public launch.
- The current first implementation lets each signed-in Google account create multiple teams; add a one-team-per-user rule if required.
- The current backend service role bypasses RLS, so only trusted server code may use it. Do not expose `.env` or commit it.

## Notes / limitations
- The participant selects a problem statement after registering. Admin must populate active problems.
- Email sending is synchronous; a large bulk campaign can take time. For production scale, use a background worker or email provider.
- Status `selected` means payment verified/final selection. `attended` is the attendance marker.
- The payment QR itself must be supplied by the organizers; no payment credentials or QR have been invented.
