"""Tier 2 Playwright public application form filler with strict anti-bypass guards."""

from pathlib import Path
import tempfile

from playwright.sync_api import Page, sync_playwright

from app.services.apply.ats_submitters import SubmissionOutcome

_CAPTCHA_SELECTORS = (
    'iframe[src*="recaptcha"]',
    'iframe[src*="hcaptcha"]',
    'iframe[src*="turnstile"]',
    ".g-recaptcha",
    ".h-captcha",
    "#cf-turnstile",
    "[data-sitekey]",
)

_CAPTCHA_TEXT_HINTS = (
    "verify you are human",
    "i am not a robot",
    "complete the captcha",
    "cloudflare turnstile",
)

_LOGIN_OTP_TEXT_HINTS = (
    "sign in to apply",
    "log in to apply",
    "login to apply",
    "create an account to apply",
    "one-time password",
    "enter otp",
    "verification code",
)

_CONFIRMATION_TEXT_HINTS = (
    "thank you for applying",
    "application received",
    "application submitted",
    "we have received your application",
    "thanks for applying",
    "successfully submitted",
)

_FIELD_ALIASES: list[tuple[tuple[str, ...], str]] = [
    (("first_name", "firstname", "first name", "fname", "given name"), "first_name"),
    (("last_name", "lastname", "last name", "lname", "surname", "family name"), "last_name"),
    (("full_name", "fullname", "full name", "your name", "candidate name", "name"), "full_name"),
    (("email", "e-mail"), "email"),
    (("phone", "mobile", "telephone", "contact number"), "phone"),
    (("location", "city", "address"), "location"),
    (("linkedin",), "linkedin_url"),
    (("github",), "github_url"),
    (("portfolio", "website", "personal site"), "portfolio_url"),
    (("years_of_experience", "years of experience", "experience", "yoe"), "years_of_experience"),
    (("work_authorization", "work authorization", "authorized to work", "visa", "sponsorship"), "work_authorization"),
    (("notice_period", "notice period", "notice", "availability"), "notice_period"),
    (("expected_salary", "expected salary", "compensation", "ctc"), "expected_salary"),
    (("willing_to_relocate", "relocate", "relocation"), "willing_to_relocate"),
    (("cover_letter", "cover letter", "comments", "additional information"), "cover_letter"),
]


def detect_manual_gate(page: Page) -> str | None:
    """Detect CAPTCHA, anti-bot gates, OTP prompts, or login walls without bypassing them."""
    for sel in _CAPTCHA_SELECTORS:
        if page.locator(sel).count() > 0:
            return "CAPTCHA / anti-bot widget detected on application form."

    if page.locator('input[type="password"]:visible').count() > 0:
        return "Account login (password field) required on application portal."

    body_text = (page.inner_text("body") or "").lower()
    for hint in _CAPTCHA_TEXT_HINTS:
        if hint in body_text:
            return f"Human verification challenge detected ('{hint}')."

    for hint in _LOGIN_OTP_TEXT_HINTS:
        if hint in body_text:
            return f"Login or OTP verification required ('{hint}')."

    return None


def _match_field_value(
    descriptor: str,
    mapped_fields: dict[str, str],
    saved_qa: dict[str, str],
) -> str | None:
    desc_lower = " ".join(descriptor.lower().split())
    if not desc_lower:
        return None

    for aliases, key in _FIELD_ALIASES:
        if any(alias in desc_lower for alias in aliases):
            val = mapped_fields.get(key, "")
            return val if val != "" else None

    for q_label, ans_val in saved_qa.items():
        if q_label.lower() in desc_lower or desc_lower in q_label.lower():
            return ans_val if ans_val != "" else None

    return None


class PlaywrightFormFiller:
    """Fills and submits permitted public web application forms using Playwright Chromium."""

    def __init__(self, headless: bool = True, timeout_ms: int = 15000) -> None:
        self.headless = headless
        self.timeout_ms = timeout_ms

    def submit_form(
        self,
        *,
        job_url: str,
        mapped_fields: dict[str, str],
        saved_qa: dict[str, str],
        resume_filename: str,
        resume_bytes: bytes,
    ) -> SubmissionOutcome:
        if not job_url.startswith(("http://", "https://")):
            return SubmissionOutcome(
                status="MANUAL_ACTION_REQUIRED",
                blocker_reason="Invalid or unsupported application URL scheme.",
            )

        with tempfile.TemporaryDirectory() as tmp_dir:
            pdf_path = Path(tmp_dir) / (resume_filename or "resume.pdf")
            pdf_path.write_bytes(resume_bytes)

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=self.headless)
                context = browser.new_context()
                page = context.new_page()
                page.set_default_timeout(self.timeout_ms)

                try:
                    resp = page.goto(job_url, wait_until="domcontentloaded")
                    if resp is not None and resp.status >= 400:
                        return SubmissionOutcome(
                            status="FAILED",
                            message=f"Application page returned HTTP {resp.status}.",
                        )
                    page.wait_for_timeout(800)

                    # Navigate to apply view when ATS landing page shows JD first (e.g. Lever/Ashby)
                    if page.locator("form").count() == 0:
                        low_url = job_url.lower()
                        if "lever.co" in low_url and not low_url.rstrip("/").endswith("/apply"):
                            page.goto(job_url.rstrip("/") + "/apply", wait_until="domcontentloaded")
                            page.wait_for_timeout(800)
                        elif "ashbyhq.com" in low_url and not low_url.rstrip("/").endswith("/application"):
                            page.goto(job_url.rstrip("/") + "/application", wait_until="domcontentloaded")
                            page.wait_for_timeout(800)
                        else:
                            apply_trigger = page.locator(
                                'a:has-text("Apply for this job"), a:has-text("Apply Now"), button:has-text("Apply for this job"), button:has-text("Apply")'
                            ).first
                            if apply_trigger.count() > 0 and apply_trigger.is_visible():
                                apply_trigger.click()
                                page.wait_for_load_state("domcontentloaded")
                                page.wait_for_timeout(800)

                    gate_reason = detect_manual_gate(page)
                    if gate_reason:
                        return SubmissionOutcome(
                            status="MANUAL_ACTION_REQUIRED",
                            blocker_reason=gate_reason,
                        )

                    form = page.locator("form").first
                    if form.count() == 0:
                        return SubmissionOutcome(
                            status="MANUAL_ACTION_REQUIRED",
                            blocker_reason="No standard HTML application form found on page.",
                        )

                    unmapped_required: list[str] = []
                    filled_fields: list[str] = []

                    # Upload resume PDF if file input exists
                    file_inputs = form.locator('input[type="file"]')
                    if file_inputs.count() > 0:
                        file_inputs.first.set_input_files(str(pdf_path))
                        filled_fields.append("resume_file")

                    # Fill visible text/email/tel/url/number/textarea/select controls
                    controls = form.locator(
                        'input:not([type="hidden"]):not([type="submit"]):not([type="button"]):not([type="file"]):not([type="checkbox"]):not([type="radio"]), textarea, select'
                    )
                    count = controls.count()
                    for idx in range(count):
                        el = controls.nth(idx)
                        if not el.is_visible():
                            continue

                        el_id = el.get_attribute("id") or ""
                        el_name = el.get_attribute("name") or ""
                        el_placeholder = el.get_attribute("placeholder") or ""
                        el_aria = el.get_attribute("aria-label") or ""
                        label_text = ""
                        if el_id:
                            lbl = form.locator(f'label[for="{el_id}"]').first
                            if lbl.count() > 0:
                                label_text = lbl.inner_text() or ""

                        descriptor = " ".join(
                            part for part in (label_text, el_aria, el_placeholder, el_name, el_id) if part
                        )
                        is_req = el.get_attribute("required") is not None or el.get_attribute("aria-required") == "true"

                        val = _match_field_value(descriptor, mapped_fields, saved_qa)
                        if val is None:
                            if is_req:
                                unmapped_required.append(label_text.strip() or el_name or el_id or f"field_{idx}")
                            continue

                        tag_name = el.evaluate("node => node.tagName.toLowerCase()")
                        if tag_name == "select":
                            try:
                                el.select_option(label=val)
                            except Exception:
                                el.select_option(value=val)
                        else:
                            el.fill(val)
                        filled_fields.append(el_name or el_id or label_text.strip())

                    if unmapped_required:
                        return SubmissionOutcome(
                            status="MANUAL_ACTION_REQUIRED",
                            blocker_reason=(
                                "Unmapped required form fields need user input: "
                                + ", ".join(unmapped_required)
                            ),
                            details={"filled_fields": filled_fields},
                        )

                    submit_btn = form.locator('button[type="submit"], input[type="submit"]').first
                    if submit_btn.count() == 0:
                        return SubmissionOutcome(
                            status="MANUAL_ACTION_REQUIRED",
                            blocker_reason="Could not locate form submit button.",
                        )

                    submit_btn.click()
                    page.wait_for_load_state("domcontentloaded")

                    post_gate = detect_manual_gate(page)
                    if post_gate:
                        return SubmissionOutcome(
                            status="MANUAL_ACTION_REQUIRED",
                            blocker_reason=post_gate,
                        )

                    post_text = (page.inner_text("body") or "").lower()
                    if any(hint in post_text for hint in _CONFIRMATION_TEXT_HINTS):
                        return SubmissionOutcome(
                            status="SUBMITTED",
                            confirmation_ref=f"WEB-{page.url[:60]}",
                            message="Form filled and submitted via Playwright; confirmation text verified.",
                            details={"filled_fields": filled_fields, "final_url": page.url},
                        )

                    return SubmissionOutcome(
                        status="MANUAL_ACTION_REQUIRED",
                        blocker_reason="Form submitted/clicked but explicit confirmation message could not be verified.",
                        details={"filled_fields": filled_fields, "final_url": page.url},
                    )
                except Exception as exc:
                    return SubmissionOutcome(
                        status="FAILED",
                        message=f"Playwright form-fill error: {exc}",
                    )
                finally:
                    context.close()
                    browser.close()
