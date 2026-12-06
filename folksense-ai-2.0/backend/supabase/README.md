# Supabase setup for FolkSense sign-in

`backend/.env` already points at the project (`SUPABASE_URL`, `SUPABASE_ANON_KEY`,
`AUTH_PROVIDER=supabase`). These dashboard steps switch on the rest.

## 1. Email codes instead of links (required for the code screen)

Authentication → Emails → Templates → **Confirm signup**. Replace the body with
something that shows the code, for example:

```html
<h2>Your FolkSense code</h2>
<p>Enter this code to confirm your email:</p>
<p style="font-size:28px;letter-spacing:6px"><strong>{{ .Token }}</strong></p>
<p>It expires shortly and works once.</p>
```

Keep *Confirm email* switched on (Authentication → Sign In / Providers → Email).

## 2. Real email delivery (required for anyone outside your Supabase team)

Supabase's built-in mail only reaches members of your Supabase organisation and
is limited to a few emails per hour. For real users set up custom SMTP:
Authentication → Emails → SMTP Settings (Resend, Brevo, SendGrid, Gmail SMTP…).

## 3. Phone sign-in with SMS codes

Authentication → Sign In / Providers → **Phone** → enable, then choose an SMS
provider (Twilio, Twilio Verify, MessageBird, Vonage or Textlocal) and paste its
credentials. For testing without paying for SMS, add *Test phone numbers and
OTPs* on the same page (e.g. `919876543210=123456`).

## 4. "No account — please sign up" message

Open SQL Editor → New query, paste `account_status.sql` from this folder, Run.
Without it the sign-in screen falls back to "Email or password is incorrect".

## 5. Redirect URL

Authentication → URL Configuration → add `http://localhost:3000/` so password
reset links come back to the app.
