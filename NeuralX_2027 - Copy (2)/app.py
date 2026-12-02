
import os
import re
import uuid
import smtplib

from email.message import EmailMessage
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, render_template, request, jsonify

from dotenv import load_dotenv
from supabase import create_client, Client
from werkzeug.utils import secure_filename


load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "change-this-secret")
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

BUCKET = os.getenv("SUPABASE_BUCKET", "neuralx-files")

ADMIN_EMAILS = {
    email.strip().lower()
    for email in os.getenv("ADMIN_EMAILS", "").split(",")
    if email.strip()
}

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    raise RuntimeError("Supabase credentials are missing in .env")

if not SUPABASE_URL.startswith("https://"):
    raise RuntimeError("Invalid SUPABASE_URL in .env")

sb: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)

CERTIFICATE_PATH = "admin/e_certificate.pdf"
PPT_TEMPLATE_PATH = "admin/ppt_template.pptx"
PAYMENT_QR_PATH = "admin/payment_qr"


# --------------------------------------------------
# GENERAL HELPERS
# --------------------------------------------------

def api_error(message, code=400):
    return jsonify({
        "ok": False,
        "error": message
    }), code


def normalize_email(email):
    return str(email or "").strip().lower()


def normalize_mobile(mobile):
    return re.sub(r"[^0-9]", "", str(mobile or ""))


def normalize_utr(utr):
    return str(utr or "").strip().upper()


def current_user():
    token = request.headers.get("Authorization", "")

    if not token.startswith("Bearer "):
        return None

    token = token.split(" ", 1)[1].strip()

    try:
        result = sb.auth.get_user(token)
        return result.user
    except Exception as e:
        print("AUTHENTICATION ERROR:", str(e))
        return None


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        user = current_user()

        if not user:
            return api_error(
                "Please sign in with Google again.",
                401
            )

        request.current_user = user
        return fn(*args, **kwargs)

    return wrapped


def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        user = current_user()

        if not user:
            return api_error(
                "Authentication required.",
                401
            )

        if normalize_email(user.email) not in ADMIN_EMAILS:
            return api_error(
                "You are not authorized to access the admin portal.",
                403
            )

        request.current_user = user
        return fn(*args, **kwargs)

    return wrapped


def team_code():
    return "NX27-" + uuid.uuid4().hex[:6].upper()


# --------------------------------------------------
# EMAIL
# --------------------------------------------------

def send_email(to_email, subject, body):
    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    port = int(os.getenv("SMTP_PORT", "587"))

    sender = os.getenv("SMTP_EMAIL", "").strip()
    password = os.getenv("SMTP_APP_PASSWORD", "").replace(" ", "").strip()

    if not sender or not password:
        raise RuntimeError(
            "Configure SMTP_EMAIL and SMTP_APP_PASSWORD in .env"
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(body)

    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        smtp.login(sender, password)
        smtp.send_message(msg)

    print("EMAIL SENT SUCCESSFULLY TO:", to_email)


# --------------------------------------------------
# FILE HELPERS
# --------------------------------------------------

def upload_file(file, folder, allowed):
    if not file or not file.filename:
        raise ValueError("Please select a file.")

    name = secure_filename(file.filename)

    if "." not in name:
        raise ValueError("Invalid filename.")

    extension = name.rsplit(".", 1)[-1].lower()

    if extension not in allowed:
        raise ValueError("Unsupported file type.")

    file_data = file.read()

    if not file_data:
        raise ValueError("The selected file is empty.")

    path = f"{folder}/{uuid.uuid4().hex}_{name}"

    sb.storage.from_(BUCKET).upload(
        path,
        file_data,
        {
            "content-type": file.mimetype or "application/octet-stream",
            "upsert": "false"
        }
    )

    return path


def signed_url(path, expires=3600):
    result = sb.storage.from_(BUCKET).create_signed_url(
        path,
        expires
    )

    return result.get("signedURL") or result.get("signedUrl")


def is_duplicate_error(error):
    message = str(error).lower()

    return (
        "23505" in message
        or "duplicate key" in message
        or "unique constraint" in message
    )


def replace_storage_file(path, file_data, content_type):
    try:
        sb.storage.from_(BUCKET).upload(
            path,
            file_data,
            {
                "content-type": content_type,
                "upsert": "true"
            }
        )
    except Exception as e:
        raise RuntimeError(
            f"Storage upload failed: {str(e)}"
        )


# --------------------------------------------------
# PUBLIC PAGES
# --------------------------------------------------

@app.get("/")
def home():
    return render_template("index.html")


@app.get("/participant")
def participant():
    return render_template("participant.html")


@app.get("/admin")
def admin_page():
    return render_template("admin.html")


# --------------------------------------------------
# AUTHENTICATION
# --------------------------------------------------

@app.get("/api/me")
@login_required
def me():
    user = request.current_user

    return jsonify({
        "ok": True,
        "email": user.email,
        "is_admin": normalize_email(user.email) in ADMIN_EMAILS
    })


# --------------------------------------------------
# PROBLEM STATEMENTS
# --------------------------------------------------

@app.get("/api/problems")
@login_required
def problems():
    try:
        rows = (
            sb.table("problem_statements")
            .select("id,title,domain,description")
            .eq("is_active", True)
            .order("title")
            .execute()
            .data
        )

        return jsonify({
            "ok": True,
            "problems": rows
        })

    except Exception as e:
        print("PROBLEM STATEMENTS ERROR:", str(e))
        return api_error(str(e), 500)


# --------------------------------------------------
# TEAM REGISTRATION
# --------------------------------------------------

@app.post("/api/teams")
@login_required
def create_team():

    data = request.get_json(silent=True) or {}
    members = data.get("members", [])

    if not isinstance(members, list) or not 2 <= len(members) <= 4:
        return api_error(
            "A team must contain 2 to 4 members."
        )

    domain = (data.get("domain") or "").strip()

    allowed_domains = [
        "AI & Data Science",
        "Full Stack Development",
        "Cybersecurity",
        "HealthTech",
        "Open Innovation"
    ]

    if domain not in allowed_domains:
        return api_error("Choose a valid domain.")

    owner = request.current_user

    try:
        existing_team = (
            sb.table("teams")
            .select("id")
            .eq("created_by", owner.id)
            .execute()
            .data
        )

        if existing_team:
            return api_error(
                "You have already registered a team.",
                409
            )

        emails = []
        mobiles = []
        member_rows = []

        for index, member in enumerate(members):

            required = [
                "name",
                "reg_no",
                "college",
                "mobile",
                "email"
            ]

            if not isinstance(member, dict):
                return api_error("Invalid member information.")

            if any(
                not str(member.get(field, "")).strip()
                for field in required
            ):
                return api_error(
                    "Complete every field for every team member."
                )

            email = normalize_email(member["email"])
            mobile = normalize_mobile(member["mobile"])

            if not re.fullmatch(
                r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
                email
            ):
                return api_error("Enter a valid email address.")

            if len(mobile) < 10 or len(mobile) > 15:
                return api_error("Enter a valid mobile number.")

            if email in emails:
                return api_error(
                    "Duplicate email found within your team."
                )

            if mobile in mobiles:
                return api_error(
                    "Duplicate mobile number found within your team."
                )

            emails.append(email)
            mobiles.append(mobile)

            member_rows.append({
                "name": member["name"].strip(),
                "reg_no": member["reg_no"].strip(),
                "college": member["college"].strip(),
                "mobile": mobile,
                "email": email,
                "is_leader": index == 0
            })

        existing_members = (
            sb.table("team_members")
            .select("email,mobile")
            .execute()
            .data
        )

        existing_emails = {
            normalize_email(member.get("email"))
            for member in existing_members
        }

        existing_mobiles = {
            normalize_mobile(member.get("mobile"))
            for member in existing_members
        }

        for email in emails:
            if email in existing_emails:
                return api_error(
                    f"Email {email} is already registered.",
                    409
                )

        for mobile in mobiles:
            if mobile in existing_mobiles:
                return api_error(
                    "A mobile number is already registered.",
                    409
                )

        code = team_code()

        team = sb.table("teams").insert({
            "team_code": code,
            "domain": domain,
            "created_by": owner.id,
            "leader_email": normalize_email(owner.email),
            "status": "registered"
        }).execute().data[0]

        team_id = team["id"]

        for member in member_rows:
            member["team_id"] = team_id

        try:
            sb.table("team_members").insert(
                member_rows
            ).execute()

        except Exception:
            try:
                sb.table("teams").delete().eq(
                    "id", team_id
                ).execute()
            except Exception as cleanup_error:
                print("TEAM CLEANUP ERROR:", str(cleanup_error))

            raise

        # Send confirmation email to every team member.

        emails_sent = 0
        emails_failed = 0

        subject = f"NeuralX 2027 Team Registration - {code}"

        body = (
            "Congratulations!\n\n"
            "Your NeuralX 2027 team registration is successful.\n\n"
            f"Team Code: {code}\n"
            f"Domain: {domain}\n"
            f"Team Size: {len(members)}\n\n"
            "Keep this team code for future communication.\n"
            "Further instructions will be available in your participant portal.\n\n"
            "Regards,\n"
            "NeuralX 2027 Organizing Team"
        )

        for email in emails:

            try:
                send_email(email, subject, body)
                emails_sent += 1

            except Exception as email_error:
                emails_failed += 1
                print(
                    f"CONFIRMATION EMAIL FAILED for {email}:",
                    str(email_error)
                )

        return jsonify({
            "ok": True,
            "team_code": code,
            "emails_sent": emails_sent,
            "emails_failed": emails_failed,
            "email_sent": emails_failed == 0,
            "message": (
                "Team registered successfully. Confirmation emails sent."
                if emails_failed == 0
                else
                "Team registered successfully, but some confirmation emails could not be sent."
            )
        })

    except Exception as e:
        print("TEAM REGISTRATION ERROR:", str(e))

        if is_duplicate_error(e):
            return api_error(
                "Some team information is already registered. Check member emails, mobile numbers and team code.",
                409
            )

        return api_error(str(e), 500)


# --------------------------------------------------
# PARTICIPANT TEAM DETAILS
# --------------------------------------------------

@app.get("/api/my-team")
@login_required
def my_team():
    try:
        user = request.current_user

        teams = (
            sb.table("teams")
            .select("*")
            .eq("created_by", user.id)
            .order("created_at", desc=True)
            .execute()
            .data
        )

        output = []

        for team in teams:

            team["members"] = (
                sb.table("team_members")
                .select("*")
                .eq("team_id", team["id"])
                .execute()
                .data
            )

            team["problem"] = None

            if team.get("problem_id"):

                problem = (
                    sb.table("problem_statements")
                    .select("title,description")
                    .eq("id", team["problem_id"])
                    .maybe_single()
                    .execute()
                    .data
                )

                team["problem"] = problem

            output.append(team)

        return jsonify({
            "ok": True,
            "teams": output
        })

    except Exception as e:
        return api_error(str(e), 500)


# --------------------------------------------------
# SELECT PROBLEM STATEMENT
# --------------------------------------------------

@app.post("/api/teams/<team_id>/problem")
@login_required
def choose_problem(team_id):
    data = request.get_json(silent=True) or {}

    try:
        team = (
            sb.table("teams")
            .select("*")
            .eq("id", team_id)
            .eq("created_by", request.current_user.id)
            .single()
            .execute()
            .data
        )

        problem = (
            sb.table("problem_statements")
            .select("id")
            .eq("id", data.get("problem_id"))
            .eq("is_active", True)
            .single()
            .execute()
            .data
        )

        sb.table("teams").update({
            "problem_id": problem["id"]
        }).eq("id", team["id"]).execute()

        return jsonify({
            "ok": True,
            "message": "Problem statement selected."
        })

    except Exception as e:
        print("PROBLEM SELECTION ERROR:", str(e))
        return api_error(
            "Could not select this problem statement. Check the team and problem statement.",
            400
        )


# --------------------------------------------------
# PPT SUBMISSION
# --------------------------------------------------

@app.post("/api/teams/<team_id>/ppt")
@login_required
def upload_ppt(team_id):
    try:
        team = (
            sb.table("teams")
            .select("*")
            .eq("id", team_id)
            .eq("created_by", request.current_user.id)
            .single()
            .execute()
            .data
        )

        if not team.get("problem_id"):
            return api_error(
                "Select a problem statement first."
            )

        path = upload_file(
            request.files.get("ppt"),
            f"ppt/{team['team_code']}",
            {"ppt", "pptx", "pdf"}
        )

        sb.table("teams").update({
            "ppt_path": path,
            "ppt_submitted_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "status": "ppt_submitted"
        }).eq("id", team_id).execute()

        return jsonify({
            "ok": True,
            "message": "Your first-round presentation has been submitted."
        })

    except Exception as e:
        return api_error(str(e), 400)


# --------------------------------------------------
# PAYMENT SUBMISSION
# --------------------------------------------------

@app.post("/api/teams/<team_id>/payment")
@login_required
def payment(team_id):
    try:
        team = (
            sb.table("teams")
            .select("*")
            .eq("id", team_id)
            .eq("created_by", request.current_user.id)
            .single()
            .execute()
            .data
        )

        if team.get("status") not in [
            "shortlisted",
            "payment_submitted",
            "selected"
        ]:
            return api_error(
                "Payment submission is available only for shortlisted teams."
            )

        utr = normalize_utr(
            request.form.get("utr")
        )

        if len(utr) < 6:
            return api_error(
                "Enter a valid UTR/reference number."
            )

        all_teams = (
            sb.table("teams")
            .select("id,utr_number")
            .execute()
            .data
        )

        for existing_team in all_teams:

            existing_utr = normalize_utr(
                existing_team.get("utr_number")
            )

            if (
                existing_utr
                and existing_utr == utr
                and existing_team["id"] != team_id
            ):
                return api_error(
                    "This UTR has already been submitted.",
                    409
                )

        path = upload_file(
            request.files.get("screenshot"),
            f"payments/{team['team_code']}",
            {"png", "jpg", "jpeg", "webp", "pdf"}
        )

        sb.table("teams").update({
            "utr_number": utr,
            "payment_screenshot_path": path,
            "status": "payment_submitted"
        }).eq("id", team_id).execute()

        return jsonify({
            "ok": True,
            "message": "Payment details submitted for admin verification."
        })

    except Exception as e:

        if is_duplicate_error(e):
            return api_error(
                "This UTR has already been submitted.",
                409
            )

        return api_error(str(e), 400)


# --------------------------------------------------
# ADMIN DASHBOARD STATISTICS
# --------------------------------------------------

@app.get("/api/admin/stats")
@admin_required
def admin_stats():
    try:
        teams = (
            sb.table("teams")
            .select("id,status,ppt_path")
            .execute()
            .data
        )

        return jsonify({
            "ok": True,
            "registered": len(teams),

            "ppt_uploaded": sum(
                1 for team in teams
                if team.get("ppt_path")
            ),

            "shortlisted": sum(
                1 for team in teams
                if team["status"] in [
                    "shortlisted",
                    "payment_submitted",
                    "selected",
                    "attended"
                ]
            ),

            "selected": sum(
                1 for team in teams
                if team["status"] in [
                    "selected",
                    "attended"
                ]
            ),

            "payment_submitted": sum(
                1 for team in teams
                if team["status"] == "payment_submitted"
            ),

            "attended": sum(
                1 for team in teams
                if team["status"] == "attended"
            )
        })

    except Exception as e:
        return api_error(str(e), 500)


# --------------------------------------------------
# ADMIN VIEW TEAMS
# --------------------------------------------------

@app.get("/api/admin/teams")
@admin_required
def admin_teams():
    try:
        teams = (
            sb.table("teams")
            .select("*")
            .order("created_at", desc=True)
            .execute()
            .data
        )

        for team in teams:

            team["members"] = (
                sb.table("team_members")
                .select("*")
                .eq("team_id", team["id"])
                .execute()
                .data
            )

            if team.get("ppt_path"):
                team["ppt_url"] = signed_url(
                    team["ppt_path"]
                )

            if team.get("payment_screenshot_path"):
                team["payment_url"] = signed_url(
                    team["payment_screenshot_path"]
                )

            if team.get("problem_id"):

                problem = (
                    sb.table("problem_statements")
                    .select("title")
                    .eq("id", team["problem_id"])
                    .maybe_single()
                    .execute()
                    .data
                )

                team["problem_title"] = (
                    problem["title"] if problem else ""
                )

        return jsonify({
            "ok": True,
            "teams": teams
        })

    except Exception as e:
        return api_error(str(e), 500)


# --------------------------------------------------
# ADMIN UPDATE TEAM STATUS
# --------------------------------------------------

@app.post("/api/admin/teams/<team_id>/status")
@admin_required
def update_status(team_id):
    data = request.get_json(silent=True) or {}

    status = (data.get("status") or "").strip()

    allowed = {
        "shortlisted",
        "not_shortlisted",
        "selected",
        "attended",
        "registered",
        "ppt_submitted"
    }

    if status not in allowed:
        return api_error("Invalid status.")

    try:
        team = (
            sb.table("teams")
            .select("*")
            .eq("id", team_id)
            .single()
            .execute()
            .data
        )

        sb.table("teams").update({
            "status": status
        }).eq("id", team_id).execute()

        emails = [
            member["email"]
            for member in (
                sb.table("team_members")
                .select("email")
                .eq("team_id", team_id)
                .execute()
                .data
            )
            if member.get("email")
        ]

        subject = None
        body = None

        if status == "shortlisted":

            subject = "NeuralX 2027 – Shortlisted"

            body = (
                f"Congratulations! Team {team['team_code']} "
                "has been shortlisted for the next stage.\n\n"
                "Please pay ₹400 per team using the official QR code "
                "and submit the payment screenshot and UTR in your portal."
            )

        elif status == "not_shortlisted":

            subject = "NeuralX 2027 – First Round Result"

            body = (
                "Thank you for participating in the first round. "
                f"Team {team['team_code']} has not been shortlisted.\n\n"
                "We appreciate your effort and interest in NeuralX 2027."
            )

        elif status == "selected":

            subject = "NeuralX 2027 – Final Selection"

            body = (
                f"Congratulations! Team {team['team_code']} "
                "has been selected for NeuralX 2027.\n\n"
                "Further event instructions will be shared by the organizers."
            )

        sent = 0
        failed = 0

        if subject:

            for email in set(emails):

                try:
                    send_email(email, subject, body)
                    sent += 1

                except Exception as e:
                    failed += 1
                    print("STATUS EMAIL FAILED:", email, str(e))

        return jsonify({
            "ok": True,
            "message": "Team status updated.",
            "emails_sent": sent,
            "emails_failed": failed
        })

    except Exception as e:
        return api_error(str(e), 500)


# --------------------------------------------------
# ADMIN VERIFY PAYMENT
# --------------------------------------------------

@app.post("/api/admin/teams/<team_id>/payment-verify")
@admin_required
def verify_payment(team_id):
    data = request.get_json(silent=True) or {}

    approved = data.get("approved") is True

    try:
        team = (
            sb.table("teams")
            .select("*")
            .eq("id", team_id)
            .single()
            .execute()
            .data
        )

        new_status = "selected" if approved else "shortlisted"

        sb.table("teams").update({
            "status": new_status,
            "payment_verified": approved
        }).eq("id", team_id).execute()

        emails = [
            member["email"]
            for member in (
                sb.table("team_members")
                .select("email")
                .eq("team_id", team_id)
                .execute()
                .data
            )
            if member.get("email")
        ]

        if approved:
            subject = "NeuralX 2027 – Payment Verified"

            body = (
                f"Your payment for team {team['team_code']} "
                "has been verified.\n\n"
                "Your registration is confirmed."
            )

        else:
            subject = "NeuralX 2027 – Payment Needs Review"

            body = (
                f"The payment for team {team['team_code']} "
                "could not be verified.\n\n"
                "Please contact the organizers."
            )

        sent = 0
        failed = 0

        for email in set(emails):

            try:
                send_email(email, subject, body)
                sent += 1

            except Exception as e:
                failed += 1
                print("PAYMENT EMAIL FAILED:", email, str(e))

        return jsonify({
            "ok": True,
            "message": "Payment verification updated.",
            "emails_sent": sent,
            "emails_failed": failed
        })

    except Exception as e:
        return api_error(str(e), 500)


# --------------------------------------------------
# ADMIN BULK EMAIL
# --------------------------------------------------

@app.post("/api/admin/email")
@admin_required
def bulk_email():
    data = request.get_json(silent=True) or {}

    group = data.get("group")
    subject = (data.get("subject") or "").strip()
    body = (data.get("body") or "").strip()

    if not subject or not body:
        return api_error(
            "Subject and message are required."
        )

    try:
        teams = (
            sb.table("teams")
            .select("id,status")
            .execute()
            .data
        )

        if group == "shortlisted":

            chosen = [
                team for team in teams
                if team["status"] in [
                    "shortlisted",
                    "payment_submitted",
                    "selected",
                    "attended"
                ]
            ]

        elif group == "selected":

            chosen = [
                team for team in teams
                if team["status"] in [
                    "selected",
                    "attended"
                ]
            ]

        else:
            chosen = teams

        recipients = set()

        for team in chosen:

            members = (
                sb.table("team_members")
                .select("email")
                .eq("team_id", team["id"])
                .execute()
                .data
            )

            for member in members:

                if member.get("email"):
                    recipients.add(member["email"])

        sent = 0
        failed = 0

        for email in recipients:

            try:
                send_email(email, subject, body)
                sent += 1

            except Exception as e:
                failed += 1
                print("BULK EMAIL FAILED:", email, str(e))

        return jsonify({
            "ok": True,
            "sent": sent,
            "failed": failed
        })

    except Exception as e:
        return api_error(str(e), 500)


# --------------------------------------------------
# ADMIN UPLOAD E-CERTIFICATE
# --------------------------------------------------

@app.post("/api/admin/upload-certificate")
@admin_required
def upload_certificate():
    file = request.files.get("certificate")

    if not file or not file.filename:
        return api_error("Please select a certificate PDF.")

    if not file.filename.lower().endswith(".pdf"):
        return api_error("Only PDF certificates are allowed.")

    file_data = file.read()

    if not file_data:
        return api_error("The selected file is empty.")

    if not file_data.startswith(b"%PDF-"):
        return api_error("The selected file is not a valid PDF.")

    try:
        replace_storage_file(
            CERTIFICATE_PATH,
            file_data,
            "application/pdf"
        )

        return jsonify({
            "ok": True,
            "success": True,
            "message": "E-Certificate uploaded successfully."
        })

    except Exception as e:
        return api_error(str(e), 500)


# --------------------------------------------------
# PARTICIPANT DOWNLOAD E-CERTIFICATE
# --------------------------------------------------

@app.get("/api/certificate/download")
@login_required
def download_certificate():
    try:
        user = request.current_user

        teams = (
            sb.table("teams")
            .select("id,ppt_path")
            .eq("created_by", user.id)
            .execute()
            .data
        )

        eligible_team = next(
            (
                team for team in teams
                if team.get("ppt_path")
            ),
            None
        )

        if not eligible_team:
            return api_error(
                "Submit your PPT before downloading the certificate.",
                403
            )

        certificate_url = signed_url(
            CERTIFICATE_PATH
        )

        return jsonify({
            "ok": True,
            "success": True,
            "download_url": certificate_url
        })

    except Exception as e:
        return api_error(str(e), 500)


# --------------------------------------------------
# ADMIN UPLOAD PPT TEMPLATE
# --------------------------------------------------

@app.post("/api/admin/upload-template")
@admin_required
def upload_template():
    file = request.files.get("template")

    if not file or not file.filename:
        return api_error("Please select a PPT template.")

    if not file.filename.lower().endswith(".pptx"):
        return api_error("Only PPTX files are allowed.")

    file_data = file.read()

    if not file_data:
        return api_error("The selected file is empty.")

    try:
        replace_storage_file(
            PPT_TEMPLATE_PATH,
            file_data,
            "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        )

        return jsonify({
            "ok": True,
            "success": True,
            "message": "PPT template uploaded successfully."
        })

    except Exception as e:
        return api_error(str(e), 500)


# --------------------------------------------------
# PARTICIPANT DOWNLOAD PPT TEMPLATE
# --------------------------------------------------

@app.get("/api/template/download")
def download_template():
    try:
        template_url = signed_url(
            PPT_TEMPLATE_PATH
        )

        if not template_url:
            raise RuntimeError("No download URL returned.")

        return jsonify({
            "ok": True,
            "success": True,
            "download_url": template_url
        })

    except Exception as e:
        print("TEMPLATE DOWNLOAD ERROR:", str(e))
        return api_error(
            "PPT template has not been uploaded yet.",
            404
        )


# --------------------------------------------------
# ADMIN UPLOAD / REPLACE PAYMENT QR
# --------------------------------------------------

@app.post("/api/admin/upload-payment-qr")
@admin_required
def upload_payment_qr():
    file = request.files.get("qr")

    if not file or not file.filename:
        return api_error("Please select a QR image.")

    extension = file.filename.rsplit(".", 1)[-1].lower()

    content_types = {
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp"
    }

    if extension not in content_types:
        return api_error(
            "Only PNG, JPG, JPEG and WEBP images are allowed."
        )

    file_data = file.read()

    if not file_data:
        return api_error("The selected file is empty.")

    if len(file_data) > 5 * 1024 * 1024:
        return api_error(
            "Maximum QR image size is 5 MB."
        )

    try:
        replace_storage_file(
            PAYMENT_QR_PATH,
            file_data,
            content_types[extension]
        )

        return jsonify({
            "ok": True,
            "message": "Payment QR uploaded successfully."
        })

    except Exception as e:
        return api_error(str(e), 500)


# --------------------------------------------------
# PARTICIPANT DISPLAY PAYMENT QR
# --------------------------------------------------

@app.get("/api/payment/qr")
def get_payment_qr():
    try:
        result = sb.storage.from_(BUCKET).create_signed_url(
            PAYMENT_QR_PATH,
            3600
        )

        url = (
            result.get("signedURL")
            or result.get("signedUrl")
        )

        if not url:
            raise RuntimeError("QR signed URL was not returned.")

        return jsonify({
            "ok": True,
            "uploaded": True,
            "url": url
        })

    except Exception as e:
        print("PAYMENT QR ERROR:", str(e))

        return jsonify({
            "ok": True,
            "uploaded": False
        })


# --------------------------------------------------
# ERROR HANDLERS
# --------------------------------------------------

@app.errorhandler(413)
def too_large(error):
    return api_error(
        "File too large. Maximum upload size is 20 MB.",
        413
    )


@app.errorhandler(404)
def not_found(error):
    return api_error(
        "Requested page or API endpoint not found.",
        404
    )


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.getenv("PORT", "5000")),
        debug=False
    )
