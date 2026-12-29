"""Dedicated Google Calendar integration. Imported only for --google."""
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
from urllib.parse import quote
import uuid
from zoneinfo import ZoneInfo

import keyring
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from requests import RequestException

from providers import CalendarProvider, MARKER, parse, split_title, labeled

API = "https://www.googleapis.com/calendar/v3/calendars"
TOKEN = "https://oauth2.googleapis.com/token"
SCOPES = ["openid", "https://www.googleapis.com/auth/userinfo.email",
          "https://www.googleapis.com/auth/calendar.app.created"]
SERVICE = "calendar-agent-bridge"


def request(session, method, url, **kwargs):
    try:
        response = session.request(method, url, timeout=20, allow_redirects=False, **kwargs)
        if response.status_code in (404, 410, 412) and method in ("PATCH", "GET") and "/events/" in url:
            return None
        if not 200 <= response.status_code < 300:
            reason = ""
            if response.status_code == 403:
                error = response.json().get("error", {})
                reasons = [item.get("reason") for item in error.get("errors", [])]
                if "accessNotConfigured" in reasons or any(
                        d.get("reason") == "SERVICE_DISABLED" for d in error.get("details", [])):
                    reason = " - enable Google Calendar API in the OAuth project"
                elif "insufficientPermissions" in reasons:
                    reason = " - check calendar permission"
            raise RuntimeError("Google HTTP {}{}".format(response.status_code, reason))
        return response.json()
    except (RequestException, ValueError) as exc:
        raise RuntimeError("Google connection or response error") from exc


def authorize(profile, client, zone):
    ZoneInfo(zone)
    config = profile / "calendar.json"
    existing = json.loads(config.read_text(encoding="utf-8")) if config.exists() else None
    pending = profile / "pending.json"
    if not existing and pending.exists():
        account = json.loads(pending.read_text(encoding="utf-8"))["account"]
        saved = keyring.get_password(SERVICE, account)
        if saved:
            data = json.loads(saved)
            data.pop("email")
            with AuthorizedSession(Credentials(token=None, token_uri=TOKEN, **data)) as session:
                return create_calendar(session, config, account, zone)
    settings = json.loads(client.read_text(encoding="utf-8"))["installed"]
    # Restrict OAuth endpoints even when given the wrong JSON file
    desktop = {"installed": {"auth_uri": "https://accounts.google.com/o/oauth2/auth",
                             "token_uri": TOKEN, "client_id": settings["client_id"],
                             "client_secret": settings["client_secret"]}}
    flow = InstalledAppFlow.from_client_config(desktop, SCOPES, autogenerate_code_verifier=True)
    try:
        creds = flow.run_local_server(host="127.0.0.1", port=0, prompt="consent",
                                      authorization_prompt_message="Approve access in your browser.",
                                      timeout_seconds=300)
    except Warning as error:
        granted = set(getattr(error, "new_scope", []))
        if SCOPES[2] not in granted:
            raise RuntimeError("Select the calendar permission during Google consent") from error
        if not set(SCOPES).issubset(granted):
            raise RuntimeError("Missing Google identity permission") from error
        raise RuntimeError("Unexpected additional Google permissions") from error
    if not set(SCOPES).issubset(flow.oauth2session.token.get("scope", [])):
        raise RuntimeError("Missing required Google permissions")
    if not creds.refresh_token:
        raise RuntimeError("Google did not issue offline access")
    account = existing["account"] if existing else str(uuid.uuid4())
    with AuthorizedSession(creds) as session:
        user = request(session, "GET", "https://openidconnect.googleapis.com/v1/userinfo")
        if not user.get("email_verified"):
            raise RuntimeError("Google email not verified")
        secret = json.dumps(dict(refresh_token=creds.refresh_token, client_id=creds.client_id,
                                 client_secret=creds.client_secret, email=user["email"]))
        if existing:
            old = keyring.get_password(SERVICE, account)
            if not old or json.loads(old)["email"].casefold() != user["email"].casefold():
                raise RuntimeError("Use the original account and Windows profile")
            url = API + "/" + quote(existing["calendar"], safe="") + "/events"
            request(session, "GET", url, params={"maxResults": 1})
            keyring.set_password(SERVICE, account, secret)
            return "reconnected"
        keyring.set_password(SERVICE, account, secret)
        pending.write_text(json.dumps({"account": account}), encoding="utf-8")
        return create_calendar(session, config, account, zone)


def create_calendar(session, config, account, zone):
    calendar = request(session, "POST", API, json={"summary": "AI Tasks", "timeZone": zone})
    with config.open("x", encoding="utf-8") as file:
        json.dump(dict(account=account, calendar=calendar["id"], zone=zone,
                       since=datetime.now(timezone.utc).isoformat()), file)
    config.with_name("pending.json").unlink(missing_ok=True)
    return "connected"


class GoogleCalendar(CalendarProvider):
    def __init__(self, profile):
        config = json.loads((profile / "calendar.json").read_text(encoding="utf-8"))
        saved = keyring.get_password(SERVICE, config["account"])
        if not saved:
            raise RuntimeError("Google authorization unavailable for this OS account")
        secret = json.loads(saved)
        self.email = secret.pop("email").casefold()
        self.zone = ZoneInfo(config["zone"])
        self.since = datetime.fromisoformat(config["since"])
        self.calendar = config["calendar"]
        self.url = API + "/" + quote(self.calendar, safe="") + "/events"
        self.session = AuthorizedSession(Credentials(token=None, token_uri=TOKEN, **secret))

    def close(self):
        self.session.close()

    def due(self, row, clock):
        now = datetime.now(self.zone)
        return row["day"] == now.date().isoformat() and clock <= now.strftime("%H:%M")

    def decode(self, event):
        if (not event or event.get("status") != "confirmed" or event.get("attendees")
                or event.get("attendeesOmitted") or event.get("eventType", "default") != "default"
                or event.get("creator", {}).get("email", "").casefold() != self.email
                or event.get("organizer", {}).get("email") != self.calendar
                or not event.get("etag") or not event.get("updated")
                or not event.get("created") or event.get("privateCopy")):
            return None
        if datetime.fromisoformat(event["created"].replace("Z", "+00:00")) < self.since:
            return None
        start = event.get("start", {})
        if "dateTime" in start:
            stamp = datetime.fromisoformat(start["dateTime"].replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                return None
            stamp = stamp.astimezone(self.zone)
            day = stamp.date().isoformat()
        else:
            stamp = None
            day = start.get("date")
        if day != datetime.now(self.zone).date().isoformat():
            return None
        raw = event.get("description", "")
        notes = html.unescape(re.sub(r"<[^>]+>", "", re.sub(
            r"(?i)<(?:br\s*/?|/p|/div)>", "\n", raw))).replace("\r\n", "\n")
        if stamp and notes.startswith("@codex\n"):
            notes = stamp.strftime("@codex %H:%M") + notes[6:]
        clock = parse(notes)
        if not clock:
            return None
        label, title = split_title(event.get("summary", ""))
        return clock, dict(id=event["id"], day=day, notes=notes, title=title, label=label,
                           updated_at=event["updated"], etag=event["etag"], raw=raw)

    def candidates(self, baseline=False):
        start = datetime.now(self.zone).replace(hour=0, minute=0, second=0, microsecond=0)
        params = {"timeMin": start.isoformat(), "timeMax": (start + timedelta(days=1)).isoformat(),
                  "singleEvents": "true", "showDeleted": "false", "maxResults": 250}
        while True:
            page = request(self.session, "GET", self.url, params=params)
            for event in page.get("items", []):
                task = self.decode(event)
                if task:
                    yield task
            if not page.get("nextPageToken"):
                break
            params["pageToken"] = page["nextPageToken"]

    def event_url(self, row):
        return self.url + "/" + quote(row["id"], safe="")

    def current(self, row):
        fresh = self.decode(request(self.session, "GET", self.event_url(row)))
        return bool(fresh and fresh[1] == row)

    def progress(self, row, status):
        if row["label"] == status:
            return True
        result = request(self.session, "PATCH", self.event_url(row),
                         headers={"If-Match": row["etag"]}, json={"summary": labeled(row, status)})
        fresh = self.decode(result)
        if not fresh or fresh[1]["label"] != status:
            return False
        row.update(fresh[1])
        return True

    def deliver(self, row, answer):
        header = MARKER + datetime.now(self.zone).strftime("%Y-%m-%d %H:%M")
        text = html.escape(answer).replace("\n", "<br>")
        description = row["raw"] + "<br><br>" + header + "<br>" + text
        body = {"description": description}
        if row["label"]:
            body["summary"] = labeled(row, "delivered")
        result = request(self.session, "PATCH", self.event_url(row),
                         headers={"If-Match": row["etag"]}, json=body)
        return result is not None
