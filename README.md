# Tharick HR careers

Job board for Tharick HR. Staff post openings from a dashboard; candidates browse job cards, save roles, and apply in one click with a pre-filled email (Gmail, Outlook, their mail app, or copy) or on the company's own site.

## Run locally

```bash
cd tharickhr                       # folder with manage.py
source ../env/bin/activate
pip install -r requirements.txt
cp .env.example .env               # then fill in the values
python manage.py migrate
python manage.py createsuperuser   # your admin login
python manage.py seed_jobs         # optional: 3 sample jobs
python manage.py runserver
```

- Careers site: http://localhost:8000/
- Admin dashboard: http://localhost:8000/dashboard/ (staff accounts only)
- Django admin: http://localhost:8000/admin/

## Google and LinkedIn sign-in

Each button appears on the sign-in page once its client ID is in `.env`.

**Google**: Google Cloud Console > APIs & Services > Credentials > Create OAuth client ID (Web application).
Authorized redirect URI: `http://localhost:8000/accounts/google/login/callback/`

**LinkedIn**: linkedin.com/developers > Create app > Products > add *Sign In with LinkedIn using OpenID Connect*.
Authorized redirect URL: `http://localhost:8000/accounts/oidc/linkedin/login/callback/`

In production, replace `http://localhost:8000` with your real domain and set `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`.

## How applying works

- Staff choose per role, under **Where applications go**, any mix of **Email**, **WhatsApp** and **Company link**. Only the title is required; everything else can be skipped and added later.
- WhatsApp opens the candidate's ready-made application in WhatsApp, addressed to the role's number (or `COMPANY_WHATSAPP` if the role has none). The subject becomes the bold first line. Numbers without a country code are treated as Indian (+91).
- The application email is a template with placeholders such as `{job_title}`, `{name}` and `{phone}`. Lines whose placeholders the candidate hasn't filled are dropped, so the email never shows blanks.
- Signed-in candidates get the email filled from **My profile**. Anyone else can type a few quick details or skip and write it themselves.
- Candidates can keep up to 10 resumes (PDF or Word, 5 MB each) under **My profile > Your resumes**. They can view, download, rename or delete each one, and mark one as **active**. On a job page they can pick which resume to include. The application then carries a link that only staff can open, and the dashboard records which resume went with each application.
- Email and WhatsApp links can't attach files, so the link is included and candidates can attach the file as well.
- **Auto fill from resume.** When a candidate uploads a PDF or .docx resume, empty profile fields are filled from it: name, mobile (with country code), location, current role, experience, notice period, skills, LinkedIn and website. Nothing they typed is overwritten. **Fill profile** on a resume opens a review page to compare and pick what to use; skills are added, not replaced. On job pages, visitors who aren't signed in can use **Fill from my resume** to fill the quick-apply boxes. That file is read once and not stored (limit 20 reads per hour per visitor). Reading happens on this server; no outside service sees the resume. Scanned (image-only) PDFs and old .doc files can't be read.
- **Private share links.** Each resume has a link like `/r/<40-character hash>/<name>-<resume-title>/`. The hash is an HMAC of the candidate's name, username and that resume file, keyed with `DJANGO_SECRET_KEY`, so links can't be guessed or counted. Applications include this link so employers can open the resume without an account. The page isn't indexed by search engines or cached by browsers and Cloudflare. Candidates can **Copy link** or press ↻ to make a new one (the old link stops working). Deleting the resume or suspending the account closes the link. Changing `DJANGO_SECRET_KEY` doesn't break existing links, because each hash is stored when it's made.
- Resume files are private. Only the owner and staff can open them, and they're deleted when the resume or the account is removed.
- Mobile numbers have a country code picker (India by default; Gulf countries, Singapore, UK, US and more) and are saved as e.g. `+971 501234567`.
- Skills on jobs and profiles use an "Add skill" box. Type a skill and press Enter or comma; suggestions come from skills already used on the site.
- The dashboard counts an "apply" each time someone opens the email draft or the company link, once per person per role per day. It can't see whether the email was actually sent.

## Messages

- Admins: **Dashboard > Messages** lists conversations, with unread ones marked. To start one, press **Message** next to an applicant on the Applications page, or search for a candidate by name, email or phone. The conversation page shows the candidate's profile, resume and the roles they applied to.
- Candidates: **Messages** in the top bar (with an unread count), or **Message us here** in the Ask us menu.
- New messages appear on an open page within about 8 seconds.
- An email alert goes out for the first unread message in a batch: to the candidate when an admin writes, and to `COMPANY_EMAIL` when a candidate writes. Set the `EMAIL_*` values in `.env` to actually send email; without them, emails are printed in the server terminal.
- People who applied without signing in have no inbox on the site. Their row on the Applications page has Email, WhatsApp and Call buttons instead.

## Managing candidates

**Dashboard > Candidates** lists every candidate account with its status, sign-up method, applications and last sign-in. You can search and filter by Active or Suspended.

- **Suspend**: signs them out right away and blocks sign-in (they see an "account suspended" page). You can add a note that only staff see. Their data is kept.
- **Reactivate**: lets them sign in again.
- **Remove**: permanently deletes the account with its profile, resume, applications, saved jobs and messages.

Admin accounts don't appear here and can't be suspended or removed from this page. Use Django admin for those.

## Deleting an opening

Use **Delete** in the Roles list or at the bottom of the edit page. It asks for confirmation and removes the role along with its application records and saves (messages keep their text). To stop applications but keep the history, use **Close** instead.

## Contact options

The floating **Ask us** button, the box on each job page, and the footer link to Instagram DM, LinkedIn and email. Set `COMPANY_WHATSAPP` in `.env` to add a WhatsApp chat option.

## Tests

```bash
python manage.py test jobs
```

## Public URL (Cloudflare Tunnel)

The site is published from this Mac at **https://tharickhr.hostlanetechnolab.com** through the Cloudflare tunnel `tharickhr`. Its config is `~/.cloudflared/config-tharickhr.yml` (separate from the other tunnels in `config.yml`). **Easiest:** double-click `start.command` (in the folder that holds `env`). It updates the database, starts the app and the tunnel, keeps the Mac awake, and opens the site. Close its Terminal window (or press Ctrl+C) to stop everything. Logs go to `logs/server.log` and `logs/tunnel.log` next to it.

To do the same by hand, both of these must be running:

```bash
# 1. the app
cd tharickhr && ../env/bin/python manage.py runserver 127.0.0.1:8000
# 2. the tunnel (in another terminal)
cloudflared tunnel --config ~/.cloudflared/config-tharickhr.yml run tharickhr
```

Always pass `--config ~/.cloudflared/config-tharickhr.yml`. Without it, cloudflared reads `config.yml` and uses the zydwell tunnel instead.

`.env` has `DJANGO_DEBUG=0`, the public host in `DJANGO_ALLOWED_HOSTS` and `https://tharickhr.hostlanetechnolab.com` in `DJANGO_CSRF_TRUSTED_ORIGINS`. Google sign-in needs `https://tharickhr.hostlanetechnolab.com/accounts/google/login/callback/` in the OAuth client's **Authorized redirect URIs**.


## Matches and job alerts

- **Match score.** For signed-in candidates, each role gets a 0–100 score from their profile: skills (60), city or remote (20) and experience against the role's minimum (20). Without listed skills on a role, the title is compared with the candidate's role and skills. Scores show on the home page's moving "Your best matches" deck, on every job card, on Saved jobs, and as a panel on the job page with the skills they have or lack.
- **Job alert emails.** When a role goes live (posted as Open, or Published from the Roles list), candidates whose score is at least `JOB_ALERT_MIN_SCORE` (60 by default) get an email with the role, their match and an Apply button. Candidates choose on their profile: matching roles (default), every new role, or none. Each email has a one-click unsubscribe link. Nobody gets two emails for the same role. Suspended accounts and staff are skipped. Sending runs in the background, and the dashboard says how many candidates are being emailed.
- Emails are only really sent once `EMAIL_HOST` and friends are set in `.env`. Until then they're printed in `logs/server.log`.

## Notifications

Messages such as "Successfully signed in" pop up at the top right (bottom on phones) and close by themselves after a few seconds. Errors stay until closed. Hovering pauses the timer.

## Sharing jobs

Every job page and job card has a **Share** button. On phones it opens the phone's own share sheet. On computers it opens a menu: WhatsApp, LinkedIn, Facebook, X, Telegram, Email, Copy link (and "More apps" where the browser supports it).

Shared links show a preview card. Each job gets a 1200×630 picture at `/jobs/<slug>/share.jpg`, drawn by `jobs/share_image.py` with the job title, company, location, work mode, job type and salary. The home page uses `/share.jpg`. The page head carries the Open Graph and Twitter tags pointing at them. The fonts in `jobs/fonts/` are Bricolage Grotesque and Public Sans under the SIL Open Font License (license files included).

WhatsApp and LinkedIn keep a copy of a link's preview for a while. After editing a job, use LinkedIn's Post Inspector to refresh it there.
