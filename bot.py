import hashlib
import os
import re
from datetime import datetime, timedelta, timezone

import requests
from bs4 import BeautifulSoup

supabase = None

def create_supabase_client():
    from supabase import create_client

    url = os.environ.get("SUPABASE_URL")
    service_role_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    if not url:
        raise RuntimeError("Missing required GitHub Actions secret: SUPABASE_URL.")
    if not service_role_key:
        raise RuntimeError(
            "Missing required GitHub Actions secret: SUPABASE_SERVICE_ROLE_KEY; "
            "refusing to fall back to SUPABASE_KEY."
        )
    print("Supabase authentication: required SUPABASE_SERVICE_ROLE_KEY is present.")
    return create_client(url, service_role_key)

def load_telegram_bot_token(environ=None):
    """Read the configured GitHub Actions secret without logging any token characters."""
    source = os.environ if environ is None else environ
    return (source.get("TELEGRAM_BOT_TOKEN") or "").strip()

BOT_TOKEN = load_telegram_bot_token()

# الرقم الصحيح للقناة مكتوب مباشرة هنا
TELEGRAM_CHANNEL_ID = "-1004298292109"

CHANNELS = [
    "wazafne175", "syrjob", "Jobs_Bank_Syr", "SyMOAD",
    "SyrMOEgov", "SyrMOfH", "SyrSMOT", "SyrMOfA", "SyMOHEASR",
    "SyrMOfE", "SyMOSAAL", "syrianmoi", "SyrMOfj", "SyrMOfF",
    "SyMOEAI", "MOEAFT", "syrianmofaex1", "SyMOIGov", "SyMOLAAE",
    "MOPWAH", "SySMOfT", "syria_jobs", "job_syria", "syrianjobs",
    "jobs_in_syria"
]
GOVERNMENT_CHANNELS = {
    channel.casefold()
    for channel in (
        "SyMOAD", "SyrMOEgov", "SyrMOfH", "SyrSMOT", "SyrMOfA",
        "SyMOHEASR", "SyrMOfE", "SyMOSAAL", "syrianmoi", "SyrMOfj",
        "SyrMOfF", "SyMOEAI", "MOEAFT", "syrianmofaex1", "SyMOIGov",
        "SyMOLAAE", "MOPWAH", "SySMOfT",
    )
}
MAX_TELEGRAM_MESSAGES_PER_CHANNEL = 20
MAX_TELEGRAM_TEXT_CHARS = 500
SSF_JOBS_URL = "https://recruitment.ssf.gov.sy/Jobs"
SSF_BASE_URL = "https://recruitment.ssf.gov.sy"
ARABIC_MONTHS = {
    "كانون الثاني": 1, "شباط": 2, "آذار": 3, "نيسان": 4,
    "أيار": 5, "حزيران": 6, "تموز": 7, "آب": 8,
    "أيلول": 9, "تشرين الأول": 10, "تشرين الثاني": 11, "كانون الأول": 12,
}

def make_delivery_identity(channel, post_reference, text):
    reference = (post_reference or "").strip().strip("/")
    if re.fullmatch(r"[A-Za-z0-9_]+/\d+", reference):
        return f"telegram:{reference}", f"https://t.me/{reference}"

    normalized_text = re.sub(r"\s+", " ", text or "").strip()
    payload = f"{channel}\n{normalized_text}".encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    return f"sha256:{digest}", f"https://t.me/{channel}"

def build_telegram_message(title, text, source):
    excerpt = (text or "")[:MAX_TELEGRAM_TEXT_CHARS]
    excerpt = re.sub(r"(?:https?://|www\.)[^\s]+", "[رابط في المصدر الأصلي]", excerpt)
    excerpt = excerpt[:MAX_TELEGRAM_TEXT_CHARS]
    safe_title = (title or "إعلان وظيفة")[:100]
    safe_source = (source or "")[:256]
    return f"{safe_title}\n\n{excerpt}\n\nالمصدر: {safe_source}"

def send_to_telegram(title, text, source):
    if not BOT_TOKEN:
        error = "سر TELEGRAM_BOT_TOKEN غير مضبوط."
        print(f"تعذر النشر إلى Telegram: {error}")
        return {"ok": False, "message_id": None, "error": error}
    if not TELEGRAM_CHANNEL_ID:
        error = "وجهة القناة غير مضبوطة."
        print(f"تعذر النشر إلى Telegram: {error}")
        return {"ok": False, "message_id": None, "error": error}

    message = build_telegram_message(title, text, source)
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHANNEL_ID, "text": message}
    try:
        response = requests.post(url, json=payload, timeout=20)
        print(f"Telegram response: status_code={response.status_code}, text={response.text}")
        try:
            result = response.json()
        except ValueError:
            result = None

        if not response.ok or not isinstance(result, dict) or result.get("ok") is not True:
            description = result.get("description") if isinstance(result, dict) else response.text
            error = f"HTTP {response.status_code}: {description or response.text}"
            print(f"فشل النشر إلى Telegram ({error}).")
            return {"ok": False, "message_id": None, "error": error}

        message_id = None
        if isinstance(result, dict):
            message_id = (result.get("result") or {}).get("message_id")
        print(f"تم النشر إلى Telegram بنجاح (HTTP {response.status_code}).")
        return {"ok": True, "message_id": message_id, "error": None}
    except Exception as exc:
        error = str(exc)
        if BOT_TOKEN:
            error = error.replace(BOT_TOKEN, "[REDACTED]")
        print(f"خطأ في النشر للقناة: {error}")
        return {"ok": False, "message_id": None, "error": error}

def clean_title(text):
    lines = text.split("\n")
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and len(line) > 10:
            cleaned = re.sub(r"^[^\w\u0600-\u06FF]+", "", line)
            if cleaned:
                return cleaned[:100]
    return "إعلان وظيفة"

def clean_text(text):
    text = re.sub(r"المشاهدات:\s*\d+", "", text)
    text = re.sub(r"#\S+", "", text)
    return "\n".join([line.strip() for line in text.split("\n") if line.strip()])


def normalize_job_text(text):
    text = (text or "").casefold().translate(str.maketrans({
        "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ـ": ""
    }))
    text = re.sub(r"[\u064b-\u065f\u0670]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def is_job_announcement(text):
    """Accept vacancy/recruitment notices, not generic news or procurement ads."""
    normalized = normalize_job_text(text)
    if not normalized:
        return False

    procurement_terms = (
        "مناقصه", "مناقصات", "مزايده", "مزايدات", "استدراج عروض", "طلب عروض",
        "توريد", "شراء مواد", "بيع بالمزاد", "طلب تقديم اسعار", "طلب تقديم عروض",
    )
    if any(normalize_job_text(term) in normalized for term in procurement_terms):
        return False

    education_admission_terms = (
        "مفاضله", "مفاضلات", "القبول الجامعي", "مفاضله القبول", "مفاضلات القبول",
        "مفاضله الطلاب", "مفاضلات الطلاب", "القبول الطلابي", "قبول الطلاب",
        "الشهاده الثانويه", "تسجيل الطلاب", "تسجيل الطلبه",
    )
    explicit_job_terms = (
        "وظيفه", "وظائف", "شاغر", "شواغر", "فرصه عمل", "فرص عمل",
        "فرصه وظيفيه", "فرص وظيفيه", "توظيف", "التوظيف", "اعلان توظيف",
        "مسابقه التوظيف", "مسابقه للتوظيف", "مسابقه توظيف", "طلبات التوظيف",
        "job vacancy", "job vacancies", "job opening", "job openings",
        "employment opportunity", "employment opportunities", "recruitment",
        "hiring",
    )
    has_explicit_job_signal = any(
        normalize_job_text(term) in normalized for term in explicit_job_terms
    )
    if any(normalize_job_text(term) in normalized for term in education_admission_terms):
        if not has_explicit_job_signal:
            return False

    if has_explicit_job_signal:
        return True

    role_terms = (
        "موظف", "موظفه", "عامل", "فني", "مهندس", "طبيب", "ممرض", "معلم",
        "مدرس", "استاذ", "محاسب", "مراقب", "سائق", "حارس", "صيدلي",
        "اختصاصي", "اداري", "تقني", "باحث", "قابله", "مستخدم", "كوادر",
        "عاملين", "موظفين", "مدرسين", "مهندسين",
    )
    has_role = any(normalize_job_text(term) in normalized for term in role_terms)
    if not has_role:
        return False

    hiring_intent_terms = (
        "مطلوب", "مطلوبه", "مطلوبين", "بحاجه الى", "حاجتها الى", "حاجتها لشغل",
        "تعلن عن حاجتها", "تبحث عن", "استقطاب كوادر",
    )
    if any(normalize_job_text(term) in normalized for term in hiring_intent_terms):
        return True

    application_terms = (
        "تقديم", "التقديم", "التقدم", "مسابقه", "للتعيين", "التعيين", "تعيين"
    )
    has_application_context = any(
        normalize_job_text(term) in normalized for term in application_terms
    )
    has_job_role_context = any(
        normalize_job_text(term) in normalized
        for term in (
            "وظيفه", "وظائف", "التوظيف", "التعاقد", "للعمل", "الشواغر",
            "التعيين", "تعيين",
        )
    )
    return has_application_context and has_job_role_context


def fetch_telegram_jobs():
    all_jobs = []
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    gov_keywords = ["وزارة", "مديرية", "مجلس", "هيئة", "حكومة", "الجمهورية العربية السورية", "وزير", "محافظة"]
    successful_channels = 0
    failed_channels = []

    for channel in CHANNELS:
        channel_jobs = 0
        rejected_messages = 0
        try:
            response = requests.get(f"https://t.me/s/{channel}", headers=headers, timeout=15)
            response.raise_for_status()
            successful_channels += 1
            soup = BeautifulSoup(response.text, "html.parser")
            messages = soup.find_all("div", class_="tgme_widget_message_text")

            for msg in messages[-MAX_TELEGRAM_MESSAGES_PER_CHANNEL:]:
                raw_text = msg.get_text(separator="\n").strip()
                if len(raw_text) < 30:
                    continue
                cleaned_text = clean_text(raw_text)
                if not is_job_announcement(cleaned_text):
                    rejected_messages += 1
                    continue
                title = clean_title(cleaned_text)
                job_type = (
                    "حكومي"
                    if channel.casefold() in GOVERNMENT_CHANNELS
                    or any(word in cleaned_text for word in gov_keywords)
                    else "خاص"
                )

                message_container = msg.find_parent("div", class_="tgme_widget_message")
                post_reference = message_container.get("data-post") if message_container else None
                delivery_key, source_url = make_delivery_identity(channel, post_reference, cleaned_text)

                job = {
                    "title": title,
                    "company": f"من قناة {channel}",
                    "governorate": "سوريا",
                    "field": "عام",
                    "type": job_type,
                    "deadline": (datetime.now() + timedelta(days=14)).strftime("%Y-%m-%d"),
                    "description": cleaned_text,
                    "source": source_url,
                    "status": "pending",
                    "_telegram_delivery_key": delivery_key,
                }
                all_jobs.append(job)
                channel_jobs += 1
            print(
                f"المصدر {channel}: {channel_jobs} إعلان وظيفة مؤهل، "
                f"وتجاهل {rejected_messages} رسالة غير وظيفية من آخر "
                f"{MAX_TELEGRAM_MESSAGES_PER_CHANNEL} رسالة."
            )
        except Exception as exc:
            failed_channels.append(channel)
            print(f"فشل جلب المصدر {channel}: {exc}")

    print(f"إجمالي الإعلانات المسحوبة من المصادر: {len(all_jobs)}.")
    if failed_channels and not successful_channels:
        raise RuntimeError(
            f"تعذر الوصول إلى جميع مصادر Telegram ({len(failed_channels)} قناة)."
        )
    return all_jobs


def parse_ssf_deadline(text):
    match = re.search(
        r"آخر موعد\s+(\d{1,2})\s+(كانون الثاني|شباط|آذار|نيسان|أيار|حزيران|تموز|آب|أيلول|تشرين الأول|تشرين الثاني|كانون الأول)(?:\s+(\d{4}))?",
        text or "",
    )
    if not match:
        return (datetime.now() + timedelta(days=14)).strftime("%Y-%m-%d")
    day = int(match.group(1))
    month = ARABIC_MONTHS[match.group(2)]
    year = int(match.group(3) or datetime.now().year)
    if not match.group(3) and month < datetime.now().month:
        year += 1
    return f"{year:04d}-{month:02d}-{day:02d}"


def fetch_ssf_jobs():
    """Fetch structured vacancies from the Syrian Sovereign Fund recruitment portal."""
    response = requests.get(SSF_JOBS_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    jobs = []
    seen = set()
    for link in soup.find_all("a", href=True):
        href = link.get("href", "")
        if "/Jobs/Details/" not in href:
            continue
        source = href if href.startswith("http") else f"{SSF_BASE_URL}{href}"
        if source in seen:
            continue
        seen.add(source)
        detail = requests.get(source, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        if not detail.ok:
            continue
        detail_soup = BeautifulSoup(detail.text, "html.parser")
        title = detail_soup.title.get_text(" ", strip=True).split(" | ")[0] if detail_soup.title else link.get_text(" ", strip=True)
        text = detail_soup.get_text("\n", strip=True)
        if not title or "|" not in (detail_soup.title.get_text(" ", strip=True) if detail_soup.title else ""):
            title = link.get_text(" ", strip=True).split("آخر موعد")[0].strip() or "إعلان وظيفة"
        jobs.append({
            "title": title[:100],
            "company": "بوابة التوظيف - الصندوق السيادي السوري",
            "governorate": "سوريا",
            "field": "عام",
            "type": "حكومي",
            "deadline": parse_ssf_deadline(text),
            "description": clean_text(text)[:5000],
            "source": source,
            "status": "pending",
        })
    print(f"مصدر SSF: {len(jobs)} إعلان وظيفة مؤهل.")
    return jobs

def _claim_telegram_delivery(client, job, delivery_key):
    response = client.rpc(
        "claim_telegram_delivery",
        {
            "p_source_key": delivery_key,
            "p_source_message_url": job.get("source") or "",
            "p_channel_id": TELEGRAM_CHANNEL_ID,
            "p_title": job.get("title") or "إعلان وظيفة",
        },
    ).execute()
    rows = response.data or []
    return bool(rows and isinstance(rows[0], dict) and rows[0].get("claimed") is True)

def _record_telegram_result(client, delivery_key, send_result):
    sent = send_result.get("ok") is True
    update = {
        "status": "sent" if sent else "failed",
        "telegram_message_id": send_result.get("message_id") if sent else None,
        "sent_at": datetime.now(timezone.utc).isoformat() if sent else None,
        "last_error": None if sent else (send_result.get("error") or "Unknown Telegram error")[:1000],
    }
    client.table("telegram_delivery_log").update(update).eq("source_key", delivery_key).execute()

def save_to_supabase(jobs):
    added = 0
    duplicates = 0
    telegram_sent = 0
    telegram_failed = 0
    telegram_skipped = 0
    database_failed = 0
    delivery_log_failed = 0
    client = supabase
    if client is None:
        client = create_supabase_client()

    for job in jobs:
        job_data = {key: value for key, value in job.items() if key != "_telegram_delivery_key"}
        delivery_key = job.get("_telegram_delivery_key")
        if not delivery_key:
            channel = (job.get("company") or "").removeprefix("من قناة ")
            delivery_key, _ = make_delivery_identity(channel, None, job.get("description", ""))

        try:
            check = client.table("job_submissions").select("id").eq("title", job_data["title"]).execute()
            if not check.data:
                client.table("job_submissions").insert(job_data).execute()
                print(f"✅ تمت إضافة: {job_data['title']}")
                added += 1
            else:
                duplicates += 1
                print(f"⏩ موجود مسبقاً في job_submissions: {job_data['title']}")
        except Exception as exc:
            database_failed += 1
            print(f"❌ خطأ في قاعدة الوظائف: {exc}")

        try:
            claimed = _claim_telegram_delivery(client, job_data, delivery_key)
            if not claimed:
                telegram_skipped += 1
                print(f"⏭️ سبق تسليم الرسالة أو توجد مطالبة نشطة؛ لن تتكرر: {job_data['title']}")
                continue

            send_result = send_to_telegram(
                job_data.get("title"), job_data.get("description"), job_data.get("source")
            )
            try:
                _record_telegram_result(client, delivery_key, send_result)
            except Exception as exc:
                delivery_log_failed += 1
                print(
                    "تعذر تحديث سجل التسليم بعد محاولة Telegram؛ راجع حالة الرسالة يدويًا "
                    f"قبل إعادة التشغيل: {exc}"
                )

            if send_result.get("ok") is True:
                telegram_sent += 1
            else:
                telegram_failed += 1
        except Exception as exc:
            delivery_log_failed += 1
            print(f"❌ تعذر المطالبة بتسليم Telegram أو تحديث السجل: {exc}")

    summary = {
        "added": added,
        "duplicates": duplicates,
        "telegram_sent": telegram_sent,
        "telegram_failed": telegram_failed,
        "telegram_skipped": telegram_skipped,
        "database_failed": database_failed,
        "delivery_log_failed": delivery_log_failed,
    }
    print(
        "ملخص التشغيل: "
        f"تمت الإضافة={added}، مكرر في قاعدة الوظائف={duplicates}، "
        f"نشر Telegram ناجح={telegram_sent}، فشل Telegram={telegram_failed}، "
        f"تخطي Telegram={telegram_skipped}، فشل قاعدة البيانات={database_failed}، "
        f"فشل سجل التسليم={delivery_log_failed}"
    )
    if delivery_log_failed:
        raise RuntimeError(f"{delivery_log_failed} Telegram delivery-ledger operation(s) failed.")
    if database_failed:
        raise RuntimeError(f"{database_failed} database operation(s) failed; see the log lines above.")
    return summary

def run_bot():
    global supabase
    supabase = create_supabase_client()
    new_jobs = fetch_telegram_jobs()
    try:
        new_jobs.extend(fetch_ssf_jobs())
    except Exception as exc:
        print(f"فشل جلب مصدر SSF، ستستمر بقية المصادر: {exc}")
    if not new_jobs:
        print("لم تُعثر على إعلانات مؤهلة في الرسائل الأخيرة للمصادر.")
        return {"jobs_fetched": 0, "telegram_failed": 0}

    summary = save_to_supabase(new_jobs)
    if summary["telegram_failed"]:
        raise RuntimeError(
            f"{summary['telegram_failed']} Telegram message(s) failed after all fetched jobs were processed."
        )
    return summary

if __name__ == "__main__":
    run_bot()
