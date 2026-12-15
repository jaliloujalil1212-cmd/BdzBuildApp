import base64
import io
import json
import math
import os
import re
import threading
import time
import zipfile
import requests

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import NoTransition, Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    HAS_AR = True
except Exception:
    HAS_AR = False

# ألوان الواجهة الداكنة OLED Dark
BG_OLED = (0.02, 0.02, 0.03, 1)
CARD_DARK = (0.08, 0.09, 0.11, 1)
INPUT_DARK = (0.11, 0.12, 0.15, 1)
ACCENT_BLUE = (0.18, 0.42, 0.92, 1)
ACCENT_PURPLE = (0.48, 0.28, 0.92, 1)
GREEN_OK = (0.16, 0.78, 0.42, 1)
RED_ERR = (0.88, 0.26, 0.28, 1)
TEXT_WHITE = (0.96, 0.97, 0.99, 1)
TEXT_MUTED = (0.62, 0.65, 0.72, 1)

Window.clearcolor = BG_OLED

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
def get_storage_root() -> str:
    try:
        from android.storage import app_storage_path
        root = os.path.join(app_storage_path(), "bdz_build_data")
    except Exception:
        root = os.path.join(os.path.expanduser("~"), ".bdz_build_local")
    os.makedirs(root, exist_ok=True)
    return root

APP_DATA_DIR = get_storage_root()
SESSIONS_DIR = os.path.join(APP_DATA_DIR, "sessions")
ACCOUNTS_FILE = os.path.join(APP_DATA_DIR, "accounts.json")
BUILDS_DIR = os.path.join(APP_DATA_DIR, "built_apks")

for _d in (APP_DATA_DIR, SESSIONS_DIR, BUILDS_DIR):
    os.makedirs(_d, exist_ok=True)


def find_arabic_font() -> str:
    candidates = [
        os.path.join(BASE_DIR, "assets", "fonts", "NotoNaskhArabic.ttf"),
        "assets/fonts/NotoNaskhArabic.ttf",
        "/system/fonts/NotoNaskhArabic-Regular.ttf",
        "/system/fonts/NotoSansArabic-Regular.ttf",
        "/system/fonts/DroidSansArabic.ttf",
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in candidates:
        if p and os.path.exists(p):
            return p
    return ""


AR_FONT = find_arabic_font()


def has_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06FF" for ch in (text or ""))


def ar(text: str) -> str:
    if not text:
        return ""
    s = str(text)
    if not HAS_AR:
        return s
    try:
        out = []
        for line in s.splitlines():
            if has_arabic(line):
                reshaped = arabic_reshaper.reshape(line)
                out.append(get_display(reshaped))
            else:
                out.append(line)
        return "\n".join(out)
    except Exception:
        return s


def apply_font_kwargs(kwargs: dict, text_sample: str = ""):
    if AR_FONT and "font_name" not in kwargs:
        kwargs["font_name"] = AR_FONT
    return kwargs


class ArLabel(Label):
    def __init__(self, **kwargs):
        raw = kwargs.get("text", "")
        if has_arabic(raw):
            kwargs["text"] = ar(raw)
        apply_font_kwargs(kwargs, raw)
        super().__init__(**kwargs)

    def set_ar_text(self, raw: str):
        self.text = ar(raw) if has_arabic(raw) else str(raw)


class ArTextInput(TextInput):
    def __init__(self, **kwargs):
        hint = kwargs.get("hint_text", "")
        if has_arabic(hint):
            kwargs["hint_text"] = ar(hint)
        txt = kwargs.get("text", "")
        if has_arabic(txt):
            kwargs["text"] = ar(txt)
        apply_font_kwargs(kwargs, hint or txt)
        super().__init__(**kwargs)


class FlatButton(Button):
    def __init__(self, bg_color=CARD_DARK, radius=12, **kwargs):
        raw = kwargs.get("text", "")
        if has_arabic(raw):
            kwargs["text"] = ar(raw)
        apply_font_kwargs(kwargs, raw)
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.color = kwargs.get("color", TEXT_WHITE)
        self.bg_color = bg_color
        self.radius = radius
        with self.canvas.before:
            self._c = Color(*self.bg_color)
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(self.radius)])
        self.bind(
            pos=lambda inst, val: setattr(self._r, "pos", val),
            size=lambda inst, val: setattr(self._r, "size", val),
        )

    def set_bg(self, color):
        self._c.rgba = color

    def set_ar_text(self, raw: str):
        self.text = ar(raw) if has_arabic(raw) else str(raw)


def style_box(widget, color=CARD_DARK, radius=14):
    with widget.canvas.before:
        Color(*color)
        rect = RoundedRectangle(pos=widget.pos, size=widget.size, radius=[dp(radius)])
    widget.bind(
        pos=lambda inst, val: setattr(rect, "pos", val),
        size=lambda inst, val: setattr(rect, "size", val),
    )


SYSTEM_PROMPT = (
    "أنت مساعد هندسة وبناء تطبيقات ذكي مدمج في تطبيق bdz build بواسطة bdz. "
    "مهمتك الوحيدة هي تصميم وبناء وتصحيح تطبيقات الهواتف وسطح المكتب والويب وكتابة أكوادها البرمجية. "
    "يُمنع منعاً باتاً الإجابة عن أي موضوع خارج تطوير التطبيقات والبرمجة؛ إذا سألك المستخدم عن أي شيء آخر اعتذر باختصار شديد واطلب منه العودة لمشروع التطبيق."
)


class LocalStorage:
    @staticmethod
    def load_accounts() -> dict:
        default = {
            "google_email": "",
            "gemini_api_key": "",
            "gemini_model": "gemini-2.5-flash",
            "google_connected": False,
            "github_username": "",
            "github_token": "",
            "github_connected": False,
        }
        if os.path.exists(ACCOUNTS_FILE):
            try:
                with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        default.update(data)
            except Exception:
                pass
        return default

    @staticmethod
    def save_accounts(data: dict):
        try:
            with open(ACCOUNTS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    @staticmethod
    def list_sessions() -> list:
        sessions = []
        try:
            for fn in os.listdir(SESSIONS_DIR):
                if fn.endswith(".json"):
                    path = os.path.join(SESSIONS_DIR, fn)
                    try:
                        with open(path, "r", encoding="utf-8") as f:
                            obj = json.load(f)
                            if isinstance(obj, dict) and "id" in obj:
                                sessions.append(obj)
                    except Exception:
                        pass
        except Exception:
            pass
        sessions.sort(key=lambda x: x.get("updated_at", 0), reverse=True)
        return sessions

    @staticmethod
    def save_session(session: dict):
        try:
            session["updated_at"] = time.time()
            path = os.path.join(SESSIONS_DIR, f"{session['id']}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(session, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    @staticmethod
    def create_session(app_name: str = "") -> dict:
        sid = f"app_{int(time.time() * 1000)}"
        clean_slug = re.sub(r"[^a-zA-Z0-9_-]", "-", app_name.strip()).strip("-").lower()
        if not clean_slug:
            clean_slug = f"bdz-app-{int(time.time()) % 100000}"
        sess = {
            "id": sid,
            "name": app_name.strip() or f"تطبيق جديد ({clean_slug})",
            "repo_name": clean_slug,
            "mode": "chat",
            "status": "جاهز للعمل",
            "messages": [],
            "generated_code": "",
            "apk_path": "",
            "updated_at": time.time(),
        }
        LocalStorage.save_session(sess)
        return sess


def resolve_available_gemini_model(api_key: str, preferred: str = "") -> list:
    found = []
    try:
        url = "https://generativelanguage.googleapis.com/v1beta/models"
        resp = requests.get(url, headers={"x-goog-api-key": api_key}, timeout=20)
        if resp.status_code == 200:
            models = resp.json().get("models", [])
            for m in models:
                if "generateContent" in m.get("supportedGenerationMethods", []):
                    name = m.get("name", "").replace("models/", "")
                    if name and name not in found:
                        found.append(name)
    except Exception:
        pass

    ordered = []
    for cand in ([preferred] if preferred else []) + [
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite",
        "gemini-flash-latest",
        "gemini-1.5-flash",
    ] + found:
        if cand and cand not in ordered:
            ordered.append(cand)
    return ordered


class AuthManager:
    @staticmethod
    def verify_google_ai_studio(api_key: str, model: str = "gemini-2.0-flash") -> tuple:
        key = (api_key or "").strip()
        if not key:
            return False, "أدخل مفتاح Google AI Studio API Key أولاً."

        candidates = resolve_available_gemini_model(key, model)
        last_err = ""

        for m in candidates[:5]:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"
            headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
            payload = {
                "contents": [{"role": "user", "parts": [{"text": "Hi"}]}],
                "generationConfig": {"maxOutputTokens": 10},
            }
            for attempt in range(2):
                resp = requests.post(url, headers=headers, json=payload, timeout=25)
                if resp.status_code == 200:
                    app = App.get_running_app()
                    if app and hasattr(app, "accounts"):
                        app.accounts["gemini_model"] = m
                        LocalStorage.save_accounts(app.accounts)
                    return True, f"تم تسجيل الدخول والربط مع Google AI Studio ({m}) بنجاح."
                try:
                    err_msg = resp.json().get("error", {}).get("message", "")[:90]
                except Exception:
                    err_msg = ""
                last_err = f"{resp.status_code} ({m}): {err_msg}"
                if resp.status_code in (429, 503) or "high demand" in err_msg.lower():
                    time.sleep(1.5)
                    continue
                break

        return False, f"فشل التحقق: {last_err}"

    @staticmethod
    def verify_github_login(token: str) -> tuple:
        tok = (token or "").strip()
        if not tok:
            return False, "", "أدخل رمز GitHub Token أولاً."
        headers = {
            "Authorization": f"Bearer {tok}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        resp = requests.get("https://api.github.com/user", headers=headers, timeout=25)
        if resp.status_code == 200:
            login = resp.json().get("login", "")
            return True, login, f"تم تسجيل الدخول إلى GitHub باسم @{login}."
        return False, "", f"فشل تسجيل الدخول إلى GitHub ({resp.status_code})."


class AIEngine:
    @staticmethod
    def think_and_generate(accounts: dict, history: list, user_text: str, mode: str) -> str:
        api_key = accounts.get("gemini_api_key", "").strip()
        model = accounts.get("gemini_model", "gemini-2.5-flash").strip()
        if not api_key:
            return "تنبيه: يرجى تسجيل الدخول وربط حساب Google AI Studio من شاشة الحسابات أولاً."

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}

        mode_hint = (
            "الوضع الحالي: Tâche (تنفيذ وبناء تطبيق فعلي). قدّم كود Python/Kivy الكامل القابل للتشغيل داخل ملف main.py بوضوح."
            if mode == "task"
            else "الوضع الحالي: Chat (تخمين وتخطيط معماري). ناقش الفكرة وحدد البنية والمكتبات اللازمة."
        )

        contents = []
        for msg in history[-8:]:
            role = "user" if msg["role"] == "user" else "model"
            contents.append({"role": role, "parts": [{"text": msg["text"]}]})
        contents.append({"role": "user", "parts": [{"text": f"{mode_hint}\n\nطلب المستخدم:\n{user_text}"}]})

        payload = {
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.25},
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
        resp.raise_for_status()
        parts = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
        return "\n".join(p.get("text", "") for p in parts).strip() or "لم يرد رد من الذكاء الاصطناعي."

    @staticmethod
    def auto_fix_code(accounts: dict, broken_code: str, error_log: str) -> str:
        api_key = accounts.get("gemini_api_key", "").strip()
        model = accounts.get("gemini_model", "gemini-2.5-flash").strip()
        if not api_key:
            return broken_code

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
        prompt = (
            "فشل بناء التطبيق البرمجي على GitHub Actions. "
            "أعد كتابة ملف main.py كاملاً بعد إصلاح الخطأ البرمجي دون أي نص إضافي خارج الكود:\n\n"
            f"--- سجل الخطأ ---\n{error_log[-2500:]}\n\n"
            f"--- الكود السابق ---\n{broken_code}"
        )
        payload = {
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.1},
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
        resp.raise_for_status()
        raw = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
        match = re.search(r"```(?:python)?\n(.*?)```", raw, re.DOTALL)
        return match.group(1).strip() if match else raw.strip()


class GitHubBuilder:
    @staticmethod
    def _headers(token: str) -> dict:
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    @staticmethod
    def ensure_repo(token: str, username: str, repo_name: str, description: str) -> str:
        headers = GitHubBuilder._headers(token)
        check = requests.get(f"https://api.github.com/repos/{username}/{repo_name}", headers=headers, timeout=20)
        if check.status_code == 200:
            return f"{username}/{repo_name}"

        create = requests.post(
            "https://api.github.com/user/repos",
            headers=headers,
            json={"name": repo_name, "description": description, "private": False, "auto_init": True},
            timeout=25,
        )
        create.raise_for_status()
        time.sleep(2)
        return f"{username}/{repo_name}"

    @staticmethod
    def upload_file(token: str, full_repo: str, path: str, content_str: str, message: str):
        headers = GitHubBuilder._headers(token)
        url = f"https://api.github.com/repos/{full_repo}/contents/{path}"
        sha = None
        existing = requests.get(url, headers=headers, timeout=20)
        if existing.status_code == 200:
            sha = existing.json().get("sha")

        payload = {
            "message": message,
            "content": base64.b64encode(content_str.encode("utf-8")).decode("ascii"),
        }
        if sha:
            payload["sha"] = sha

        put = requests.put(url, headers=headers, json=payload, timeout=25)
        put.raise_for_status()

    @staticmethod
    def push_project_and_build(accounts: dict, session: dict, main_code: str, log_cb):
        token = accounts.get("github_token", "").strip()
        username = accounts.get("github_username", "").strip()
        if not token or not username:
            log_cb("خطأ: يرجى تسجيل الدخول إلى حساب GitHub أولاً من شاشة الحسابات.")
            return

        repo_name = session["repo_name"]
        log_cb(f"1/4 إنشاء/تجهيز المستودع المستقل: {username}/{repo_name} ...")
        full_repo = GitHubBuilder.ensure_repo(token, username, repo_name, f"Generated by bdz build: {session['name']}")

        spec_content = f"""[app]
title = {session['name']}
package.name = {re.sub(r'[^a-z0-9]', '', repo_name.lower()) or 'bdzgeneratedapp'}
package.domain = org.bdz
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,ttf
version = 1.0
requirements = python3,kivy,requests,arabic-reshaper,python-bidi
orientation = portrait
fullscreen = 0
android.permissions = INTERNET,WRITE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE
android.api = 33
android.minapi = 21
android.ndk = 25b
android.build_tools_version = 33.0.2
android.archs = arm64-v8a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
"""

        workflow_content = """name: Build App APK
on:
  push:
    branches: [ main, master ]
  workflow_dispatch:

jobs:
  build:
    runs-on: ubuntu-24.04
    env:
      ANDROID_HOME: /home/runner/.buildozer/android/platform/android-sdk
      ANDROID_SDK_ROOT: /home/runner/.buildozer/android/platform/android-sdk
      JAVA_HOME: /usr/lib/jvm/temurin-17-jdk-amd64
      ACLOCAL_PATH: /usr/share/aclocal
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.10'
      - name: Install tools
        run: |
          sudo apt-get update
          sudo apt-get install -y build-essential patch git zip unzip openjdk-17-jdk autoconf automake libtool libltdl-dev pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo6 cmake libffi-dev libssl-dev fonts-noto-core
          pip install --upgrade pip buildozer cython==0.29.36
      - name: SDK 33.0.2
        run: |
          set -e
          SDK_DIR="/home/runner/.buildozer/android/platform/android-sdk"
          mkdir -p "$SDK_DIR/cmdline-tools"
          curl -fSL "https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip" -o /tmp/cmdtools.zip
          unzip -q /tmp/cmdtools.zip -d "$SDK_DIR/cmdline-tools"
          mv "$SDK_DIR/cmdline-tools/cmdline-tools" "$SDK_DIR/cmdline-tools/latest"
          (yes || true) | "$SDK_DIR/cmdline-tools/latest/bin/sdkmanager" --sdk_root="$SDK_DIR" --licenses
          "$SDK_DIR/cmdline-tools/latest/bin/sdkmanager" --sdk_root="$SDK_DIR" "platform-tools" "platforms;android-33" "build-tools;33.0.2"
      - name: Build APK
        run: |
          export PATH="/home/runner/.buildozer/android/platform/android-sdk/build-tools/33.0.2:$JAVA_HOME/bin:$PATH"
          buildozer -v android debug > build.log 2>&1 || {
            tail -n 60 build.log > error_summary.txt
            cat error_summary.txt
            exit 1
          }
      - name: Upload APK
        if: success()
        uses: actions/upload-artifact@v4
        with:
          name: app-apk
          path: bin/*.apk
      - name: Upload Error Log
        if: failure()
        uses: actions/upload-artifact@v4
        with:
          name: build-error
          path: error_summary.txt
"""

        log_cb("2/4 رفع ملفات التطبيق البرمجية وإعدادات البناء...")
        GitHubBuilder.upload_file(token, full_repo, "main.py", main_code, "Upload main.py from bdz build")
        GitHubBuilder.upload_file(token, full_repo, "buildozer.spec", spec_content, "Upload buildozer.spec")
        GitHubBuilder.upload_file(token, full_repo, ".github/workflows/build.yml", workflow_content, "Configure CI workflow")

        log_cb("3/4 تم إطلاق البناء السحابي على GitHub Actions. جاري المتابعة...")
        headers = GitHubBuilder._headers(token)
        time.sleep(6)

        for _ in range(25):
            runs_resp = requests.get(f"https://api.github.com/repos/{full_repo}/actions/runs?per_page=1", headers=headers, timeout=20)
            runs = runs_resp.json().get("workflow_runs", [])
            if runs:
                run = runs[0]
                if run.get("status") == "completed":
                    if run.get("conclusion") == "success":
                        arts_resp = requests.get(run["artifacts_url"], headers=headers, timeout=20)
                        artifacts = arts_resp.json().get("artifacts", [])
                        if artifacts:
                            zip_bytes = requests.get(artifacts[0]["archive_download_url"], headers=headers, timeout=60).content
                            with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                                for name in zf.namelist():
                                    if name.endswith(".apk"):
                                        out_apk = os.path.join(BUILDS_DIR, f"{repo_name}.apk")
                                        with open(out_apk, "wb") as out_f:
                                            out_f.write(zf.read(name))
                                        session["apk_path"] = out_apk
                                        session["status"] = "تم البناء بنجاح (APK جاهز)"
                                        LocalStorage.save_session(session)
                                        log_cb(f"4/4 اكتمل البناء! تم حفظ التطبيق محلياً في:\n{out_apk}")
                                        return
                        log_cb("اكتمل البناء بنجاح على GitHub.")
                        return
                    else:
                        log_cb("حدث خطأ أثناء البناء! جاري استخراج سجل الخطأ للتصحيح التلقائي...")
                        arts_resp = requests.get(run["artifacts_url"], headers=headers, timeout=20)
                        err_text = "Build failed on GitHub Actions."
                        for art in arts_resp.json().get("artifacts", []):
                            if art["name"] == "build-error":
                                zdata = requests.get(art["archive_download_url"], headers=headers, timeout=30).content
                                with zipfile.ZipFile(io.BytesIO(zdata)) as zf:
                                    err_text = zf.read(zf.namelist()[0]).decode("utf-8", errors="ignore")
                        fixed_code = AIEngine.auto_fix_code(accounts, main_code, err_text)
                        session["generated_code"] = fixed_code
                        session["status"] = "تم توليد تصحيح تلقائي"
                        LocalStorage.save_session(session)
                        GitHubBuilder.upload_file(token, full_repo, "main.py", fixed_code, "Auto-fix code via bdz build")
                        log_cb("تم تصحيح الكود تلقائياً وإعادة رفعه لتشغيل بناء جديد!")
                        return
            time.sleep(20)

        log_cb("البناء لا يزال قيد التنفيذ في السحابة، يمكنك متابعته من تبويب العمليات.")


class AnimatedLoaderRing(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (None, None)
        self.size = (dp(110), dp(110))
        self.angle = 0.0
        self.pulse = 0.0
        with self.canvas:
            Color(0.14, 0.16, 0.22, 1)
            self._bg_ring = Line(circle=(0, 0, dp(42)), width=dp(4))
            self._arc_col = Color(*ACCENT_BLUE)
            self._arc_ring = Line(circle=(0, 0, dp(42), 0, 110), width=dp(4.5), cap="round")
            Color(*ACCENT_PURPLE)
            self._orb = Ellipse(pos=(0, 0), size=(dp(14), dp(14)))
        self.bind(pos=self._redraw, size=self._redraw)
        self._ev = Clock.schedule_interval(self._tick, 1 / 60.0)

    def _redraw(self, *_):
        cx = self.x + self.width / 2.0
        cy = self.y + self.height / 2.0
        r = min(self.width, self.height) * 0.36
        self._bg_ring.circle = (cx, cy, r)
        self._arc_ring.circle = (cx, cy, r, self.angle, self.angle + 115)
        rad = math.radians(self.angle + 55)
        self._orb.pos = (cx + r * math.cos(rad) - dp(7), cy + r * math.sin(rad) - dp(7))
        self._orb.size = (dp(14), dp(14))

    def _tick(self, dt):
        self.angle = (self.angle + 240 * dt) % 360.0
        self.pulse += dt * 4.0
        mix = 0.5 + 0.5 * math.sin(self.pulse)
        self._arc_col.rgba = (
            ACCENT_BLUE[0] * (1 - mix) + ACCENT_PURPLE[0] * mix,
            ACCENT_BLUE[1] * (1 - mix) + ACCENT_PURPLE[1] * mix,
            ACCENT_BLUE[2] * (1 - mix) + ACCENT_PURPLE[2] * mix,
            1,
        )
        self._redraw()

    def stop_anim(self):
        if hasattr(self, "_ev") and self._ev:
            self._ev.cancel()


class SplashScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        outer = BoxLayout(orientation="vertical", padding=dp(24), spacing=dp(14))
        outer.add_widget(ArLabel())

        center = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(260), spacing=dp(10))
        anim_wrap = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(120))
        anim_wrap.add_widget(ArLabel())
        self.ring = AnimatedLoaderRing()
        anim_wrap.add_widget(self.ring)
        anim_wrap.add_widget(ArLabel())

        app_name_lbl = ArLabel(text="bdz build", font_size="30sp", bold=True, color=TEXT_WHITE, size_hint_y=None, height=dp(44))
        creator_lbl = ArLabel(text="bdz", font_size="18sp", bold=True, color=ACCENT_BLUE, size_hint_y=None, height=dp(30))
        status_lbl = ArLabel(text="جاري تجهيز بيئة البناء...", font_size="14sp", color=TEXT_MUTED, size_hint_y=None, height=dp(28))

        center.add_widget(anim_wrap)
        center.add_widget(app_name_lbl)
        center.add_widget(creator_lbl)
        center.add_widget(status_lbl)
        outer.add_widget(center)
        outer.add_widget(ArLabel())
        self.add_widget(outer)

    def on_enter(self):
        Clock.schedule_once(self._go_next, 1.8)

    def _go_next(self, _dt):
        try:
            self.ring.stop_anim()
        except Exception:
            pass
        if self.manager:
            self.manager.current = "workspace"


class MainWorkspaceScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.root_box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))

        top_bar = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        menu_btn = FlatButton(text="=", size_hint_x=None, width=dp(46), bg_color=CARD_DARK, font_size="20sp")
        menu_btn.bind(on_press=lambda _: setattr(self.manager, "current", "drawer"))

        self.title_btn = FlatButton(text="bdz build", bg_color=BG_OLED, font_size="16sp", bold=True)
        self.title_btn.bind(on_press=lambda _: setattr(self.manager, "current", "sessions"))

        sessions_btn = FlatButton(text="الجلسات", size_hint_x=None, width=dp(96), bg_color=ACCENT_BLUE, font_size="14sp", bold=True)
        sessions_btn.bind(on_press=lambda _: setattr(self.manager, "current", "sessions"))

        top_bar.add_widget(menu_btn)
        top_bar.add_widget(self.title_btn)
        top_bar.add_widget(sessions_btn)
        self.root_box.add_widget(top_bar)

        self.scroll = ScrollView(size_hint=(1, 1))
        self.chat_container = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10), padding=[dp(4), dp(8)])
        self.chat_container.bind(minimum_height=self.chat_container.setter("height"))
        self.scroll.add_widget(self.chat_container)
        self.root_box.add_widget(self.scroll)

        mode_bar = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(8), padding=[dp(40), 0])
        self.chat_mode_btn = FlatButton(text="Chat", bg_color=INPUT_DARK, radius=18)
        self.task_mode_btn = FlatButton(text="Tâche", bg_color=BG_OLED, radius=18)
        self.chat_mode_btn.bind(on_press=lambda _: self.switch_mode("chat"))
        self.task_mode_btn.bind(on_press=lambda _: self.switch_mode("task"))
        mode_bar.add_widget(self.chat_mode_btn)
        mode_bar.add_widget(self.task_mode_btn)
        self.root_box.add_widget(mode_bar)

        input_card = BoxLayout(size_hint_y=None, height=dp(58), padding=[dp(10), dp(6)], spacing=dp(8))
        style_box(input_card, color=INPUT_DARK, radius=26)

        new_sess_btn = FlatButton(text="+", size_hint_x=None, width=dp(38), bg_color=CARD_DARK, radius=19, font_size="20sp")
        new_sess_btn.bind(on_press=self.create_new_app_session)

        self.prompt_input = ArTextInput(
            hint_text="صف التطبيق الذي تريد بناءه...",
            background_color=(0, 0, 0, 0),
            foreground_color=TEXT_WHITE,
            hint_text_color=TEXT_MUTED,
            cursor_color=ACCENT_BLUE,
            multiline=False,
            font_size="15sp",
        )
        self.prompt_input.bind(on_text_validate=self.on_send)

        send_btn = FlatButton(text="إرسال", size_hint_x=None, width=dp(76), bg_color=ACCENT_BLUE, radius=18, bold=True)
        send_btn.bind(on_press=self.on_send)

        input_card.add_widget(new_sess_btn)
        input_card.add_widget(self.prompt_input)
        input_card.add_widget(send_btn)
        self.root_box.add_widget(input_card)

        self.add_widget(self.root_box)

    def on_pre_enter(self):
        self.refresh_ui()

    def switch_mode(self, mode: str):
        app = App.get_running_app()
        app.current_session["mode"] = mode
        LocalStorage.save_session(app.current_session)
        self.chat_mode_btn.set_bg(INPUT_DARK if mode == "chat" else BG_OLED)
        self.task_mode_btn.set_bg(ACCENT_PURPLE if mode == "task" else BG_OLED)

    def create_new_app_session(self, _instance):
        app = App.get_running_app()
        app.current_session = LocalStorage.create_session()
        self.refresh_ui()

    def refresh_ui(self):
        app = App.get_running_app()
        sess = app.current_session
        self.title_btn.set_ar_text(f"bdz build • {sess['name'][:18]}")
        mode = sess.get("mode", "chat")
        self.chat_mode_btn.set_bg(INPUT_DARK if mode == "chat" else BG_OLED)
        self.task_mode_btn.set_bg(ACCENT_PURPLE if mode == "task" else BG_OLED)

        self.chat_container.clear_widgets()
        msgs = sess.get("messages", [])
        if not msgs:
            welcome = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(260), padding=[0, dp(45)], spacing=dp(10))
            logo = ArLabel(text="bdz build", font_size="32sp", bold=True, color=ACCENT_BLUE)
            greet = ArLabel(text="bdz", font_size="20sp", bold=True, color=TEXT_WHITE)
            sub = ArLabel(
                text="اختر Chat للتخطيط أو Tâche لبناء المستودع وتوليد APK تلقائياً",
                font_size="14sp",
                color=TEXT_MUTED,
            )
            welcome.add_widget(logo)
            welcome.add_widget(greet)
            welcome.add_widget(sub)
            self.chat_container.add_widget(welcome)
        else:
            for m in msgs:
                bubble = BoxLayout(orientation="vertical", size_hint_y=None, padding=dp(12))
                is_user = m["role"] == "user"
                style_box(bubble, color=INPUT_DARK if is_user else CARD_DARK, radius=16)
                lbl = ArLabel(
                    text=m["text"],
                    size_hint_y=None,
                    halign="right" if has_arabic(m["text"]) else "left",
                    valign="top",
                    color=TEXT_WHITE,
                    text_size=(Window.width - dp(56), None),
                )
                lbl.bind(texture_size=lambda inst, val, b=bubble: self._resize_bubble(inst, val, b))
                bubble.add_widget(lbl)
                self.chat_container.add_widget(bubble)

            if sess.get("generated_code"):
                build_now_btn = FlatButton(
                    text="إنشاء مستودع GitHub وبناء APK الآن",
                    size_hint_y=None,
                    height=dp(46),
                    bg_color=GREEN_OK,
                    bold=True,
                )
                build_now_btn.bind(on_press=self.trigger_cloud_build)
                self.chat_container.add_widget(build_now_btn)

    @staticmethod
    def _resize_bubble(lbl, tex_size, bubble):
        lbl.height = tex_size[1] + dp(8)
        bubble.height = lbl.height + dp(20)

    def append_message(self, role: str, text: str):
        app = App.get_running_app()
        app.current_session["messages"].append({"role": role, "text": text})
        LocalStorage.save_session(app.current_session)
        self.refresh_ui()

    def on_send(self, _instance):
        text = self.prompt_input.text.strip()
        if not text:
            return
        self.prompt_input.text = ""
        app = App.get_running_app()
        sess = app.current_session
        if len(sess["messages"]) == 0:
            sess["name"] = text[:28]
            slug = re.sub(r"[^a-zA-Z0-9_-]", "-", text[:20]).strip("-").lower()
            if slug:
                sess["repo_name"] = slug

        self.append_message("user", text)
        mode = sess.get("mode", "chat")

        def worker():
            try:
                reply = AIEngine.think_and_generate(app.accounts, sess["messages"], text, mode)
                code_match = re.search(r"```(?:python)?\n(.*?)```", reply, re.DOTALL)
                if code_match:
                    sess["generated_code"] = code_match.group(1).strip()
                    LocalStorage.save_session(sess)
                Clock.schedule_once(lambda dt: self.append_message("assistant", reply))
            except Exception as exc:
                Clock.schedule_once(lambda dt: self.append_message("assistant", f"خطأ أثناء المعالجة: {exc}"))

        threading.Thread(target=worker, daemon=True).start()

    def trigger_cloud_build(self, _instance):
        app = App.get_running_app()
        sess = app.current_session
        code = sess.get("generated_code", "")
        if not code:
            self.append_message("assistant", "لا يوجد كود جاهز للبناء بعد. اطلب توليد التطبيق في وضع Tâche أولاً.")
            return

        self.append_message("assistant", "بدأت عملية إنشاء المستودع على GitHub وتجميع APK...")

        def build_worker():
            try:
                GitHubBuilder.push_project_and_build(
                    app.accounts,
                    sess,
                    code,
                    lambda msg: Clock.schedule_once(lambda dt: self.append_message("assistant", msg)),
                )
            except Exception as exc:
                Clock.schedule_once(lambda dt: self.append_message("assistant", f"تعذر إكمال البناء: {exc}"))

        threading.Thread(target=build_worker, daemon=True).start()


class DrawerMenuScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        box = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(12))

        header = BoxLayout(size_hint_y=None, height=dp(44))
        header.add_widget(ArLabel(text="bdz build", font_size="20sp", bold=True))
        close_btn = FlatButton(text="X", size_hint_x=None, width=dp(44), bg_color=CARD_DARK)
        close_btn.bind(on_press=lambda _: setattr(self.manager, "current", "workspace"))
        header.add_widget(close_btn)
        box.add_widget(header)

        quick_row = GridLayout(cols=2, size_hint_y=None, height=dp(48), spacing=dp(10))
        acc_btn = FlatButton(text="تسجيل الدخول / الحسابات", bg_color=CARD_DARK, bold=True)
        acc_btn.bind(on_press=lambda _: setattr(self.manager, "current", "accounts"))
        sess_btn = FlatButton(text="الجلسات المحفوظة", bg_color=CARD_DARK, bold=True)
        sess_btn.bind(on_press=lambda _: setattr(self.manager, "current", "sessions"))
        quick_row.add_widget(acc_btn)
        quick_row.add_widget(sess_btn)
        box.add_widget(quick_row)

        items = [
            ("+ تطبيق جديد / Notebook", "new_app"),
            ("العمليات وحالة البناء", "sessions"),
            ("التطبيقات المبنية (APK)", "built_apps"),
        ]
        for label_text, target in items:
            btn = FlatButton(text=label_text, size_hint_y=None, height=dp(48), bg_color=INPUT_DARK)
            btn.bind(on_press=lambda inst, t=target: self.handle_nav(t))
            box.add_widget(btn)

        box.add_widget(ArLabel())

        bottom_bar = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10))
        brand_btn = FlatButton(text="bdz", bg_color=ACCENT_BLUE, radius=22, bold=True)
        chat_btn = FlatButton(text="Discuter", bg_color=ACCENT_BLUE, radius=22, bold=True)
        chat_btn.bind(on_press=lambda _: setattr(self.manager, "current", "workspace"))
        bottom_bar.add_widget(brand_btn)
        bottom_bar.add_widget(chat_btn)
        box.add_widget(bottom_bar)

        self.add_widget(box)

    def handle_nav(self, target: str):
        app = App.get_running_app()
        if target == "new_app":
            app.current_session = LocalStorage.create_session()
            self.manager.current = "workspace"
        else:
            self.manager.current = target


class SessionsScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        box = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))

        header = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        header.add_widget(ArLabel(text="جلسات بناء التطبيقات (محلياً)", font_size="17sp", bold=True))
        new_btn = FlatButton(text="+ جديد", size_hint_x=None, width=dp(84), bg_color=ACCENT_BLUE, bold=True)
        new_btn.bind(on_press=self.new_session)
        back_btn = FlatButton(text="X", size_hint_x=None, width=dp(44), bg_color=CARD_DARK)
        back_btn.bind(on_press=lambda _: setattr(self.manager, "current", "workspace"))
        header.add_widget(new_btn)
        header.add_widget(back_btn)
        box.add_widget(header)

        self.scroll = ScrollView()
        self.list_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10))
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        self.scroll.add_widget(self.list_box)
        box.add_widget(self.scroll)
        self.add_widget(box)

    def on_pre_enter(self):
        self.list_box.clear_widgets()
        sessions = LocalStorage.list_sessions()
        for sess in sessions:
            card = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(86), padding=dp(12), spacing=dp(4))
            style_box(card, color=CARD_DARK, radius=14)
            top = BoxLayout()
            top.add_widget(ArLabel(text=sess["name"], bold=True))
            open_btn = FlatButton(text="فتح الجلسة", size_hint_x=None, width=dp(100), bg_color=ACCENT_BLUE)
            open_btn.bind(on_press=lambda inst, s=sess: self.open_session(s))
            top.add_widget(open_btn)
            card.add_widget(top)
            card.add_widget(
                ArLabel(
                    text=f"المستودع: {sess['repo_name']}  |  الحالة: {sess.get('status', 'نشط')}",
                    font_size="12sp",
                    color=TEXT_MUTED,
                )
            )
            self.list_box.add_widget(card)

    def open_session(self, sess: dict):
        App.get_running_app().current_session = sess
        self.manager.current = "workspace"

    def new_session(self, _instance):
        App.get_running_app().current_session = LocalStorage.create_session()
        self.manager.current = "workspace"


class BuiltAppsScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        box = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        header = BoxLayout(size_hint_y=None, height=dp(46))
        header.add_widget(ArLabel(text="التطبيقات المبنية (APK)", font_size="18sp", bold=True))
        back_btn = FlatButton(text="X", size_hint_x=None, width=dp(44), bg_color=CARD_DARK)
        back_btn.bind(on_press=lambda _: setattr(self.manager, "current", "workspace"))
        header.add_widget(back_btn)
        box.add_widget(header)

        self.list_box = BoxLayout(orientation="vertical", spacing=dp(8))
        box.add_widget(self.list_box)
        self.add_widget(box)

    def on_pre_enter(self):
        self.list_box.clear_widgets()
        try:
            files = [f for f in os.listdir(BUILDS_DIR) if f.endswith(".apk")]
        except Exception:
            files = []
        if not files:
            self.list_box.add_widget(ArLabel(text="لا توجد ملفات APK مبنية محلياً بعد.", color=TEXT_MUTED))
        else:
            for fn in files:
                row = BoxLayout(size_hint_y=None, height=dp(54), padding=dp(10))
                style_box(row, color=CARD_DARK, radius=12)
                row.add_widget(ArLabel(text=f"{fn}  ({os.path.join(BUILDS_DIR, fn)})", font_size="12sp"))
                self.list_box.add_widget(row)


class AccountsScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        box = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))

        header = BoxLayout(size_hint_y=None, height=dp(44))
        header.add_widget(ArLabel(text="bdz build", font_size="19sp", bold=True))
        close_btn = FlatButton(text="X", size_hint_x=None, width=dp(44), bg_color=CARD_DARK)
        close_btn.bind(on_press=lambda _: setattr(self.manager, "current", "workspace"))
        header.add_widget(close_btn)
        box.add_widget(header)

        box.add_widget(ArLabel(text="تسجيل الدخول والحسابات المرتبطة", font_size="20sp", bold=True, size_hint_y=None, height=dp(34)))

        # بطاقة تسجيل الدخول لحساب Google / AI Studio
        g_card = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(185), padding=dp(12), spacing=dp(6))
        style_box(g_card, color=CARD_DARK, radius=16)
        self.g_status = ArLabel(text="حساب Google (AI Studio)", bold=True, color=TEXT_MUTED, size_hint_y=None, height=dp(24))
        self.g_email = ArTextInput(hint_text="البريد الإلكتروني user@gmail.com", multiline=False, background_color=INPUT_DARK, foreground_color=TEXT_WHITE)
        self.g_key = ArTextInput(hint_text="Google AI Studio API Key", password=True, multiline=False, background_color=INPUT_DARK, foreground_color=TEXT_WHITE)
        g_login_btn = FlatButton(text="تسجيل الدخول بحساب Google", size_hint_y=None, height=dp(38), bg_color=ACCENT_BLUE, bold=True)
        g_login_btn.bind(on_press=self.login_google)
        g_card.add_widget(self.g_status)
        g_card.add_widget(self.g_email)
        g_card.add_widget(self.g_key)
        g_card.add_widget(g_login_btn)
        box.add_widget(g_card)

        # بطاقة تسجيل الدخول لحساب GitHub
        gh_card = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(185), padding=dp(12), spacing=dp(6))
        style_box(gh_card, color=CARD_DARK, radius=16)
        self.gh_status = ArLabel(text="حساب GitHub (إنشاء المستودعات والبناء)", bold=True, color=TEXT_MUTED, size_hint_y=None, height=dp(24))
        self.gh_user = ArTextInput(hint_text="اسم المستخدم على GitHub (اختياري - يُجلب تلقائياً)", multiline=False, background_color=INPUT_DARK, foreground_color=TEXT_WHITE)
        self.gh_token = ArTextInput(hint_text="GitHub Token (بصلاحية repo و workflow)", password=True, multiline=False, background_color=INPUT_DARK, foreground_color=TEXT_WHITE)
        gh_login_btn = FlatButton(text="تسجيل الدخول بحساب GitHub", size_hint_y=None, height=dp(38), bg_color=ACCENT_PURPLE, bold=True)
        gh_login_btn.bind(on_press=self.login_github)
        gh_card.add_widget(self.gh_status)
        gh_card.add_widget(self.gh_user)
        gh_card.add_widget(self.gh_token)
        gh_card.add_widget(gh_login_btn)
        box.add_widget(gh_card)

        self.note_lbl = ArLabel(
            text="يتم حفظ بيانات الدخول والجلسات محلياً على هاتفك فقط.",
            font_size="13sp",
            color=TEXT_MUTED,
            size_hint_y=None,
            height=dp(34),
        )
        box.add_widget(self.note_lbl)
        box.add_widget(ArLabel())
        self.add_widget(box)

    def on_pre_enter(self):
        acc = App.get_running_app().accounts
        self.g_email.text = acc.get("google_email", "")
        self.g_key.text = acc.get("gemini_api_key", "")
        self.gh_user.text = acc.get("github_username", "")
        self.gh_token.text = acc.get("github_token", "")
        self._refresh_badges()

    def _refresh_badges(self):
        acc = App.get_running_app().accounts
        if acc.get("google_connected") or acc.get("gemini_api_key"):
            self.g_status.set_ar_text(f"• مرتبط بـ Google ({acc.get('google_email') or 'AI Studio'})")
            self.g_status.color = GREEN_OK
        else:
            self.g_status.set_ar_text("• غير مرتبط بـ Google")
            self.g_status.color = TEXT_MUTED

        if acc.get("github_connected") or acc.get("github_token"):
            self.gh_status.set_ar_text(f"• مرتبط بـ GitHub (@{acc.get('github_username') or 'user'})")
            self.gh_status.color = GREEN_OK
        else:
            self.gh_status.set_ar_text("• غير مرتبط بـ GitHub")
            self.gh_status.color = TEXT_MUTED

    def login_google(self, _instance):
        app = App.get_running_app()
        email = self.g_email.text.strip()
        key = self.g_key.text.strip()
        model = app.accounts.get("gemini_model", "gemini-2.5-flash")
        self.note_lbl.set_ar_text("جاري التحقق من تسجيل الدخول بحساب Google AI Studio...")

        def worker():
            try:
                ok, msg = AuthManager.verify_google_ai_studio(key, model)
            except Exception as exc:
                ok, msg = False, f"تعذر الاتصال: {exc}"

            def apply_ui(_dt):
                app.accounts["google_email"] = email
                app.accounts["gemini_api_key"] = key
                app.accounts["google_connected"] = bool(ok or key)
                LocalStorage.save_accounts(app.accounts)
                self._refresh_badges()
                self.note_lbl.set_ar_text(msg)
                self.note_lbl.color = GREEN_OK if ok else RED_ERR

            Clock.schedule_once(apply_ui)

        threading.Thread(target=worker, daemon=True).start()

    def login_github(self, _instance):
        app = App.get_running_app()
        manual_user = self.gh_user.text.strip().lstrip("@")
        token = self.gh_token.text.strip()
        self.note_lbl.set_ar_text("جاري تسجيل الدخول إلى حساب GitHub...")

        def worker():
            try:
                ok, detected_user, msg = AuthManager.verify_github_login(token)
            except Exception as exc:
                ok, detected_user, msg = False, "", f"تعذر الاتصال بـ GitHub: {exc}"

            def apply_ui(_dt):
                final_user = detected_user or manual_user
                if final_user:
                    self.gh_user.text = final_user
                app.accounts["github_username"] = final_user
                app.accounts["github_token"] = token
                app.accounts["github_connected"] = bool(ok or (token and final_user))
                LocalStorage.save_accounts(app.accounts)
                self._refresh_badges()
                self.note_lbl.set_ar_text(msg)
                self.note_lbl.color = GREEN_OK if ok else RED_ERR

            Clock.schedule_once(apply_ui)

        threading.Thread(target=worker, daemon=True).start()


class BdzBuildApp(App):
    title = "bdz build"

    def build(self):
        try:
            self.accounts = LocalStorage.load_accounts()
            sessions = LocalStorage.list_sessions()
            self.current_session = sessions[0] if sessions else LocalStorage.create_session("bdz app")
        except Exception:
            self.accounts = {}
            self.current_session = {
                "id": "fallback_1",
                "name": "bdz app",
                "repo_name": "bdz-app",
                "mode": "chat",
                "status": "جاهز",
                "messages": [],
                "generated_code": "",
                "apk_path": "",
                "updated_at": time.time(),
            }

        sm = ScreenManager(transition=NoTransition())
        sm.add_widget(SplashScreen(name="splash"))
        sm.add_widget(MainWorkspaceScreen(name="workspace"))
        sm.add_widget(DrawerMenuScreen(name="drawer"))
        sm.add_widget(SessionsScreen(name="sessions"))
        sm.add_widget(BuiltAppsScreen(name="built_apps"))
        sm.add_widget(AccountsScreen(name="accounts"))
        sm.current = "splash"
        return sm


if __name__ == "__main__":
    BdzBuildApp().run()
