import os
import re
import json
import time
import base64
import zipfile
import io
import threading
import requests

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle, Line
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.progressbar import ProgressBar
from kivy.uix.popup import Popup

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    def ar(text):
        if not text:
            return ""
        lines = str(text).split("\n")
        return "\n".join(get_display(arabic_reshaper.reshape(line)) for line in lines)
except Exception:
    def ar(text):
        return str(text)

Window.clearcolor = (0.04, 0.05, 0.09, 1)
SESSION_FILE = "user_session.json"


class NeonCard(BoxLayout):
    def __init__(self, border_color=(0.0, 0.9, 1.0, 1), bg_color=(0.08, 0.10, 0.16, 1), radius=16, **kwargs):
        super().__init__(**kwargs)
        self.border_color = border_color
        self.bg_color = bg_color
        self.radius = radius
        with self.canvas.before:
            self._bg = Color(*self.bg_color)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[self.radius])
            self._bd = Color(*self.border_color)
            self._line = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, self.radius), width=1.3)
        self.bind(pos=self._update_canvas, size=self._update_canvas)

    def _update_canvas(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size
        self._line.rounded_rectangle = (self.x, self.y, self.width, self.height, self.radius)


class NeonButton(Button):
    def __init__(self, accent=(0.0, 0.85, 1.0, 1), bg=(0.09, 0.14, 0.22, 1), radius=14, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.color = (1, 1, 1, 1)
        self.bold = True
        self.accent = accent
        self.bg = bg
        self.radius = radius
        with self.canvas.before:
            self._c_bg = Color(*self.bg)
            self._r_bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[self.radius])
            self._c_bd = Color(*self.accent)
            self._l_bd = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, self.radius), width=1.4)
        self.bind(pos=self._upd, size=self._upd)

    def _upd(self, *args):
        self._r_bg.pos = self.pos
        self._r_bg.size = self.size
        self._l_bd.rounded_rectangle = (self.x, self.y, self.width, self.height, self.radius)


class BdzBuildApp(App):
    def build(self):
        self.title = "Bdz Build App"
        self.session = self.load_session()
        self.current_prompt = ""
        self.current_plan = ""
        self.last_apk_url = ""
        self.last_repo_name = ""
        self.max_fix_attempts = 3

        root = BoxLayout(orientation="vertical", padding=12, spacing=10)

        # 1. الشريط العلوي
        top_bar = NeonCard(
            orientation="horizontal",
            size_hint_y=None,
            height=58,
            padding=[14, 8],
            spacing=10,
            border_color=(0.0, 1.0, 0.65, 1),
        )
        brand_lbl = Label(
            text="[b][color=#00F5D4]BDZ BUILD APP[/color][/b]  [size=12][color=#7B8CDE]by bdz[/color][/size]",
            markup=True,
            halign="left",
            valign="middle",
        )
        brand_lbl.bind(size=brand_lbl.setter("text_size"))

        settings_btn = NeonButton(
            text=ar("الإعدادات"),
            size_hint_x=None,
            width=110,
            accent=(0.0, 1.0, 0.65, 1),
        )
        settings_btn.bind(on_release=self.open_settings_popup)

        top_bar.add_widget(brand_lbl)
        top_bar.add_widget(settings_btn)
        root.add_widget(top_bar)

        # 2. شريط الحسابين
        accounts_bar = BoxLayout(orientation="horizontal", size_hint_y=None, height=48, spacing=10)

        self.google_btn = NeonButton(
            text=self._google_btn_text(),
            accent=(0.25, 0.75, 1.0, 1),
        )
        self.google_btn.bind(on_release=lambda *_: self.open_account_popup("google"))

        self.github_btn = NeonButton(
            text=self._github_btn_text(),
            accent=(0.0, 1.0, 0.55, 1),
        )
        self.github_btn.bind(on_release=lambda *_: self.open_account_popup("github"))

        accounts_bar.add_widget(self.google_btn)
        accounts_bar.add_widget(self.github_btn)
        root.add_widget(accounts_bar)

        # 3. منطقة العرض الوسطى
        center_card = NeonCard(
            orientation="vertical",
            padding=12,
            spacing=10,
            border_color=(0.0, 0.85, 1.0, 0.8),
        )

        self.status_lbl = Label(
            text=ar("مصنع تطبيقات bdz — جاهز لتحليل وبناء فكرتك"),
            size_hint_y=None,
            height=34,
            color=(0.0, 1.0, 0.75, 1),
            bold=True,
        )
        center_card.add_widget(self.status_lbl)

        self.progress = ProgressBar(max=100, value=0, size_hint_y=None, height=18)
        center_card.add_widget(self.progress)

        scroll = ScrollView()
        self.output_lbl = Label(
            text=ar("• اربط حساب Google AI Studio وحساب GitHub.\n• صف التطبيق الذي تريد بناءه في الأسفل واضغط إرسال.\n• سيقوم النظام بتحليل الفكرة وشرح تفاصيل البناء قبل التنفيذ."),
            size_hint_y=None,
            halign="right",
            valign="top",
            color=(0.9, 0.94, 1.0, 1),
            padding=[8, 8],
        )
        self.output_lbl.bind(
            width=lambda inst, w: setattr(inst, "text_size", (w - 16, None)),
            texture_size=lambda inst, ts: setattr(inst, "height", max(ts[1] + 20, 200)),
        )
        scroll.add_widget(self.output_lbl)
        center_card.add_widget(scroll)

        # أزرار الإجراءات
        action_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=48, spacing=10)

        self.build_btn = NeonButton(
            text=ar("بناء التطبيق APK"),
            accent=(0.0, 1.0, 0.6, 1),
            bg=(0.05, 0.22, 0.18, 1),
            disabled=True,
        )
        self.build_btn.bind(on_release=self.start_build_pipeline)

        self.download_btn = NeonButton(
            text=ar("نقل للتنزيلات"),
            accent=(0.0, 0.85, 1.0, 1),
            bg=(0.06, 0.18, 0.28, 1),
            disabled=True,
        )
        self.download_btn.bind(on_release=self.download_apk_to_downloads)

        action_row.add_widget(self.build_btn)
        action_row.add_widget(self.download_btn)
        center_card.add_widget(action_row)

        root.add_widget(center_card)

        # 4. شريط الإدخال السفلي منحني الحواف
        bottom_card = NeonCard(
            orientation="horizontal",
            size_hint_y=None,
            height=68,
            padding=[10, 8],
            spacing=8,
            radius=24,
            border_color=(0.0, 1.0, 0.65, 1),
            bg_color=(0.07, 0.09, 0.15, 1),
        )

        self.prompt_input = TextInput(
            hint_text=ar("صف فكرة التطبيق ومميزاته بالتفصيل هنا..."),
            multiline=True,
            background_normal="",
            background_active="",
            background_color=(0, 0, 0, 0),
            foreground_color=(1, 1, 1, 1),
            hint_text_color=(0.55, 0.65, 0.8, 1),
            cursor_color=(0.0, 1.0, 0.7, 1),
            padding=[8, 8],
        )

        self.send_btn = NeonButton(
            text=ar("إرسال"),
            size_hint_x=None,
            width=95,
            radius=20,
            accent=(0.0, 1.0, 0.65, 1),
            bg=(0.06, 0.24, 0.20, 1),
        )
        self.send_btn.bind(on_release=self.on_send_idea)

        bottom_card.add_widget(self.prompt_input)
        bottom_card.add_widget(self.send_btn)
        root.add_widget(bottom_card)

        return root

    # ---------------- إدارة الجلسة والحسابات ----------------
    def load_session(self):
        if os.path.exists(SESSION_FILE):
            try:
                with open(SESSION_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {
            "gemini_key": "",
            "github_token": "",
            "github_user": "",
            "download_dir": "/storage/emulated/0/Download",
            "model": "gemini-2.5-flash",
        }

    def save_session(self):
        with open(SESSION_FILE, "w", encoding="utf-8") as f:
            json.dump(self.session, f, ensure_ascii=False, indent=2)
        self.google_btn.text = self._google_btn_text()
        self.github_btn.text = self._github_btn_text()

    def _google_btn_text(self):
        connected = bool(self.session.get("gemini_key"))
        return ar("Google AI: متصل ✓" if connected else "تسجيل دخول Google")

    def _github_btn_text(self):
        user = self.session.get("github_user")
        return ar(f"GitHub: {user}" if user else "تسجيل دخول GitHub")

    def open_account_popup(self, provider):
        box = BoxLayout(orientation="vertical", padding=14, spacing=10)
        is_google = provider == "google"
        title_txt = "إدارة حساب Google (AI Studio)" if is_google else "إدارة حساب GitHub"

        info = Label(
            text=ar(
                "أدخل مفتاح Google AI Studio الخاص بحسابك:"
                if is_google
                else "أدخل Personal Access Token الخاص بحسابك في GitHub (صلاحية repo + workflow):"
            ),
            size_hint_y=None,
            height=48,
        )
        key_input = TextInput(
            text=self.session.get("gemini_key" if is_google else "github_token", ""),
            hint_text="AIza..." if is_google else "ghp_...",
            multiline=False,
            password=True,
            size_hint_y=None,
            height=44,
        )

        btns = BoxLayout(orientation="horizontal", size_hint_y=None, height=44, spacing=8)
        add_btn = NeonButton(text=ar("إضافة حساب"), accent=(0.0, 1.0, 0.65, 1))
        logout_btn = NeonButton(text=ar("تسجيل خروج"), accent=(1.0, 0.3, 0.4, 1))

        popup = Popup(title=ar(title_txt), content=box, size_hint=(0.9, 0.45))

        def do_add(*_):
            val = key_input.text.strip()
            if not val:
                return
            if is_google:
                self.session["gemini_key"] = val
                self.save_session()
                self.set_status("تم ربط حساب Google AI Studio بنجاح")
                popup.dismiss()
            else:
                self.set_status("جارٍ التحقق من حساب GitHub...")
                def verify():
                    try:
                        r = requests.get(
                            "https://api.github.com/user",
                            headers={"Authorization": f"token {val}"},
                            timeout=15,
                        )
                        if r.status_code == 200:
                            username = r.json().get("login", "user")
                            self.session["github_token"] = val
                            self.session["github_user"] = username
                            Clock.schedule_once(lambda *_: self.save_session())
                            Clock.schedule_once(lambda *_: self.set_status(f"تم ربط حساب GitHub: {username}"))
                            Clock.schedule_once(lambda *_: popup.dismiss())
                        else:
                            Clock.schedule_once(lambda *_: self.set_status("فشل التحقق من توكن GitHub!"))
                    except Exception as e:
                        Clock.schedule_once(lambda *_: self.set_status(f"خطأ اتصال: {e}"))
                threading.Thread(target=verify, daemon=True).start()

        def do_logout(*_):
            if is_google:
                self.session["gemini_key"] = ""
                self.set_status("تم تسجيل الخروج من Google AI Studio")
            else:
                self.session["github_token"] = ""
                self.session["github_user"] = ""
                self.set_status("تم تسجيل الخروج من GitHub")
            self.save_session()
            popup.dismiss()

        add_btn.bind(on_release=do_add)
        logout_btn.bind(on_release=do_logout)

        btns.add_widget(add_btn)
        btns.add_widget(logout_btn)
        box.add_widget(info)
        box.add_widget(key_input)
        box.add_widget(btns)
        popup.open()

    def open_settings_popup(self, *_):
        box = BoxLayout(orientation="vertical", padding=14, spacing=10)
        dir_lbl = Label(text=ar("مجلد حفظ التطبيقات (Downloads):"), size_hint_y=None, height=30)
        dir_in = TextInput(text=self.session.get("download_dir", "/storage/emulated/0/Download"), multiline=False, size_hint_y=None, height=42)

        model_lbl = Label(text=ar("نموذج AI Studio:"), size_hint_y=None, height=30)
        model_in = TextInput(text=self.session.get("model", "gemini-2.5-flash"), multiline=False, size_hint_y=None, height=42)

        save_btn = NeonButton(text=ar("حفظ الإعدادات"), size_hint_y=None, height=44, accent=(0.0, 1.0, 0.65, 1))
        popup = Popup(title=ar("إعدادات Bdz Build App"), content=box, size_hint=(0.9, 0.52))

        def save_cfg(*_):
            self.session["download_dir"] = dir_in.text.strip() or "/storage/emulated/0/Download"
            self.session["model"] = model_in.text.strip() or "gemini-2.5-flash"
            self.save_session()
            self.set_status("تم حفظ الإعدادات")
            popup.dismiss()

        save_btn.bind(on_release=save_cfg)
        box.add_widget(dir_lbl)
        box.add_widget(dir_in)
        box.add_widget(model_lbl)
        box.add_widget(model_in)
        box.add_widget(save_btn)
        popup.open()

    # ---------------- أدوات تحديث الواجهة ----------------
    def set_status(self, msg, progress=None):
        def _u(*_):
            self.status_lbl.text = ar(msg)
            if progress is not None:
                self.progress.value = progress
        Clock.schedule_once(_u)

    def set_output(self, msg):
        Clock.schedule_once(lambda *_: setattr(self.output_lbl, "text", ar(msg)))

    # ---------------- الاتصال بـ Gemini API (مقيد بالبناء + شرح تفصيلي + كفايات الفئة) ----------------
    def call_gemini(self, prompt_text, json_mode=False):
        api_key = self.session.get("gemini_key", "")
        model = self.session.get("model", "gemini-2.5-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

        system_instruction = (
            "أنت محرك بناء تطبيقات أندرويد حصري داخل نظام Bdz Build App.\n"
            "التزم بالقواعد الصارمة التالية:\n"
            "1. التخصص المطلق: أجب حصراً حول بناء التطبيقات وتصميمها وهندستها البرمجية. إذا كان طلب المستخدم لا يتعلق ببناء تطبيق (مثل دردشة عامة، أسئلة ثقافية، أو مواضيع خارج البرمجة)، ارفض فوراً بعبارة واحدة فقط: 'هذا النظام مخصص حصراً لبناء التطبيقات، يرجى وصف فكرة تطبيق للبدء.'\n"
            "2. الدقة والتفصيل التقني: عند تحليل فكرة تطبيق، اشرح بالتفصيل الدقيق كل ما سيتم بناؤه: الفئة، الشاشات، عناصر الواجهة الخارجية، المنطق البرمجي الداخلي، وآلية تخزين البيانات.\n"
            "3. الكفايات والمكتبات حسب الفئة: حدد فئة التطبيق بدقة، ولا تستخدم إلا المكتبات الأساسية والضرورية التي تخدم هذه الفئة فقط (تجنب أي مكتبات ثقيلة أو غير ضرورية تسبب أخطاء بناء في Buildozer).\n"
            "4. المباشرة: ادخل في صلب التفاصيل الهندسية للتطبيق مباشرة دون تحيات أو مقدمات."
        )

        payload = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [{"parts": [{"text": prompt_text}]}],
        }
        if json_mode:
            payload["generationConfig"] = {"responseMimeType": "application/json"}
        res = requests.post(url, json=payload, timeout=120)
        res.raise_for_status()
        data = res.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]

    # ---------------- المرحلة 1: التخمين والشرح التفصيلي لما سيبنى ----------------
    def on_send_idea(self, *_):
        idea = self.prompt_input.text.strip()
        if not idea:
            self.set_status("اكتب فكرة التطبيق أولاً!")
            return
        if not self.session.get("gemini_key"):
            self.set_status("يرجى ربط حساب Google AI Studio أولاً!")
            return

        self.current_prompt = idea
        self.build_btn.disabled = True
        self.download_btn.disabled = True
        self.set_status("جارٍ التخمين وتحليل فئة التطبيق...", 15)
        self.set_output("جارٍ الفحص الهندسي للفكرة وتحديد الكفايات اللازمة...")

        def think_worker():
            try:
                sys_prompt = (
                    f"طلب المستخدم:\n{idea}\n\n"
                    "إذا لم يكن الطلب فكرة تطبيق، نفذ قاعدة الرفض الصارمة.\n"
                    "أما إذا كان فكرة تطبيق، فاشرح بالتفصيل الدقيق باللغة العربية ما سيتم بناؤه وفق الأقسام التالية:\n"
                    "1. فئة التطبيق ونطاقه الوظيفي.\n"
                    "2. التصميم الخارجي بالتفصيل (كل شاشة، الأزرار، القوائم، الألوان، وتجربة المستخدم).\n"
                    "3. البنية الداخلية بالتفصيل (كيف تعمل الدوال، كيف تُعالج البيانات وتُحفظ محلياً أو سحابياً).\n"
                    "4. الكفايات والمكتبات المعتمدة فقط (اذكر المكتبات الضرورية حصراً لهذه الفئة وسبب اختيار كل مكتبة).\n"
                    "واختم بعبارة: 'المخطط جاهز — اضغط زر بناء التطبيق APK للبدء.'"
                )
                plan = self.call_gemini(sys_prompt, json_mode=False)
                self.current_plan = plan

                # التحقق مما إذا تم رفض الطلب لأنه خارج بناء التطبيقات
                if "مخصص حصراً لبناء التطبيقات" in plan:
                    self.set_status("طلب خارج نطاق بناء التطبيقات", 0)
                    self.set_output(plan)
                    return

                self.set_status("اكتمل التخمين التفصيلي — اضغط (بناء التطبيق APK)", 25)
                self.set_output(plan)
                Clock.schedule_once(lambda *_: setattr(self.build_btn, "disabled", False))
            except Exception as e:
                self.set_status("حدث خطأ أثناء التحليل", 0)
                self.set_output(f"تفاصيل الخطأ:\n{e}")

        threading.Thread(target=think_worker, daemon=True).start()

    # ---------------- المرحلة 2: توليد الكود + الرفع + المراقبة + الإصلاح ----------------
    def start_build_pipeline(self, *_):
        if not self.session.get("github_token") or not self.session.get("github_user"):
            self.set_status("يرجى تسجيل الدخول بحساب GitHub أولاً!")
            return

        self.build_btn.disabled = True
        self.download_btn.disabled = True
        self.last_apk_url = ""

        def pipeline_worker():
            try:
                self.set_status("جارٍ توليد الكود البرمجي المتكامل حسب كفايات الفئة...", 35)
                code_prompt = (
                    "ابنِ مشروع أندرويد كامل بلغة Python + Kivy مطابق تماماً للمخطط التفصيلي المعتمد، "
                    "مع الالتزام الصارم باستخدام المكتبات الضرورية لفئة التطبيق فقط في requirements.\n"
                    f"وصف التطبيق:\n{self.current_prompt}\n\n"
                    f"المخطط التفصيلي المعتمد:\n{self.current_plan}\n\n"
                    "تأكد أن الكود خالٍ من الأخطاء البرمجية ومكتمل الوظائف دون دوال فارغة.\n"
                    "أعد النتيجة بصيغة JSON فقط تحتوي على:\n"
                    '{"repo_name": "english-kebab-case-name", "main_py": "كود main.py الكامل", "buildozer_spec": "محتوى buildozer.spec الكامل"}'
                )
                raw_json = self.call_gemini(code_prompt, json_mode=True)
                project = json.loads(raw_json)

                repo_base = re.sub(r"[^a-zA-Z0-9\-]", "-", project.get("repo_name", "bdz-app")).strip("-") or "bdz-app"
                repo_name = f"{repo_base}-{int(time.time()) % 10000}"
                self.last_repo_name = repo_name

                main_code = project["main_py"]
                spec_code = project["buildozer_spec"]
                workflow_yml = self._default_android_workflow()

                self.set_status(f"جارٍ إنشاء المستودع {repo_name} على GitHub...", 48)
                self._create_github_repo(repo_name)

                self.set_status("جارٍ رفع الملفات إلى المستودع...", 58)
                self._upload_file(repo_name, "main.py", main_code, "Add main.py via Bdz Build App")
                self._upload_file(repo_name, "buildozer.spec", spec_code, "Add buildozer.spec via Bdz Build App")
                self._upload_file(repo_name, ".github/workflows/build.yml", workflow_yml, "Add build workflow")

                attempt = 1
                while attempt <= self.max_fix_attempts:
                    self.set_status(f"قيد البناء على GitHub (المحاولة {attempt}/{self.max_fix_attempts})...", 68)
                    run_info = self._wait_for_workflow(repo_name)
                    conclusion = run_info.get("conclusion")

                    if conclusion == "success":
                        apk_url = self._get_artifact_download_url(repo_name, run_info["id"])
                        self.last_apk_url = apk_url
                        self.set_status("انتهى البناء بنجاح! اضغط نقل للتنزيلات", 100)
                        self.set_output(
                            f"تم بناء التطبيق بنجاح!\n"
                            f"المستودع: {self.session['github_user']}/{repo_name}\n"
                            f"اضغط على زر (نقل للتنزيلات) لحفظ ملف APK في هاتفك."
                        )
                        Clock.schedule_once(lambda *_: setattr(self.download_btn, "disabled", False))
                        return

                    self.set_status(f"فشل البناء — جارٍ قراءة Logs وإصلاح الكود ({attempt})...", 72)
                    logs_tail = self._fetch_failed_logs(repo_name, run_info["id"])
                    self.set_output(f"تم اكتشاف خطأ في البناء. جارٍ قراءة السجل وإعادة التصحيح...\n\nمقتطف الخطأ:\n{logs_tail[-900:]}")

                    fix_prompt = (
                        "فشل بناء تطبيق Kivy/Buildozer على GitHub Actions.\n"
                        f"سجل الأخطاء (Logs):\n{logs_tail[-4000:]}\n\n"
                        f"الكود الحالي main.py:\n{main_code}\n\n"
                        f"ملف buildozer.spec الحالي:\n{spec_code}\n\n"
                        "أصلح الخلل البرمجي أو نقص المكتبات وأعد النتيجة بصيغة JSON فقط:\n"
                        '{"main_py": "الكود المصحح", "buildozer_spec": "ملف buildozer.spec المصحح"}'
                    )
                    fixed = json.loads(self.call_gemini(fix_prompt, json_mode=True))
                    main_code = fixed.get("main_py", main_code)
                    spec_code = fixed.get("buildozer_spec", spec_code)

                    self._upload_file(repo_name, "main.py", main_code, f"Auto-fix attempt {attempt}")
                    self._upload_file(repo_name, "buildozer.spec", spec_code, f"Auto-fix spec attempt {attempt}")
                    attempt += 1

                self.set_status("تجاوز البناء الحد الأقصى لمحاولات الإصلاح التلقائي", 0)
            except Exception as e:
                self.set_status("حدث خطأ أثناء عملية البناء", 0)
                self.set_output(f"تفاصيل الخطأ:\n{e}")
                Clock.schedule_once(lambda *_: setattr(self.build_btn, "disabled", False))

        threading.Thread(target=pipeline_worker, daemon=True).start()

    # ---------------- دوال GitHub API ----------------
    def _gh_headers(self):
        return {
            "Authorization": f"token {self.session['github_token']}",
            "Accept": "application/vnd.github+json",
        }

    def _create_github_repo(self, repo_name):
        r = requests.post(
            "https://api.github.com/user/repos",
            headers=self._gh_headers(),
            json={"name": repo_name, "private": False, "auto_init": True},
            timeout=30,
        )
        if r.status_code not in (200, 201):
            raise RuntimeError(f"فشل إنشاء المستودع: {r.text}")

    def _upload_file(self, repo_name, path, content_str, message):
        user = self.session["github_user"]
        url = f"https://api.github.com/repos/{user}/{repo_name}/contents/{path}"
        sha = None
        check = requests.get(url, headers=self._gh_headers(), timeout=20)
        if check.status_code == 200:
            sha = check.json().get("sha")

        payload = {
            "message": message,
            "content": base64.b64encode(content_str.encode("utf-8")).decode("utf-8"),
        }
        if sha:
            payload["sha"] = sha

        r = requests.put(url, headers=self._gh_headers(), json=payload, timeout=30)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"فشل رفع {path}: {r.text}")

    def _wait_for_workflow(self, repo_name):
        user = self.session["github_user"]
        url = f"https://api.github.com/repos/{user}/{repo_name}/actions/runs"
        time.sleep(8)
        prog = 70
        while True:
            r = requests.get(url, headers=self._gh_headers(), timeout=25)
            runs = r.json().get("workflow_runs", [])
            if runs:
                latest = runs[0]
                status = latest.get("status")
                if status == "completed":
                    return latest
                prog = min(94, prog + 2)
                self.set_status(f"جارٍ البناء ({status})...", prog)
            time.sleep(15)

    def _fetch_failed_logs(self, repo_name, run_id):
        user = self.session["github_user"]
        url = f"https://api.github.com/repos/{user}/{repo_name}/actions/runs/{run_id}/logs"
        r = requests.get(url, headers=self._gh_headers(), timeout=40)
        if r.status_code != 200:
            return "تعذر تنزيل ملف السجلات."
        combined = []
        with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
            for name in zf.namelist():
                if name.endswith(".txt"):
                    combined.append(zf.read(name).decode("utf-8", errors="ignore"))
        return "\n".join(combined)

    def _get_artifact_download_url(self, repo_name, run_id):
        user = self.session["github_user"]
        url = f"https://api.github.com/repos/{user}/{repo_name}/actions/runs/{run_id}/artifacts"
        r = requests.get(url, headers=self._gh_headers(), timeout=25)
        artifacts = r.json().get("artifacts", [])
        if not artifacts:
            return ""
        return artifacts[0].get("archive_download_url", "")

    def download_apk_to_downloads(self, *_):
        if not self.last_apk_url:
            self.set_status("لا يوجد رابط تنزيل جاهز حالياً!")
            return

        self.set_status("جارٍ نقل التطبيق إلى مجلد التنزيلات...")

        def dl_worker():
            try:
                r = requests.get(self.last_apk_url, headers=self._gh_headers(), timeout=90)
                r.raise_for_status()
                dl_dir = self.session.get("download_dir", "/storage/emulated/0/Download")
                os.makedirs(dl_dir, exist_ok=True)
                saved_path = ""
                with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
                    for name in zf.namelist():
                        if name.endswith(".apk"):
                            out_name = f"{self.last_repo_name}.apk"
                            saved_path = os.path.join(dl_dir, out_name)
                            with open(saved_path, "wb") as f:
                                f.write(zf.read(name))
                            break
                if saved_path:
                    self.set_status("تم نقل التطبيق إلى التنزيلات بنجاح!", 100)
                    self.set_output(f"تم حفظ ملف APK في:\n{saved_path}")
                else:
                    self.set_status("لم يُعثر على ملف APK داخل الحزمة")
            except Exception as e:
                self.set_status("فشل نقل الملف للتنزيلات")
                self.set_output(f"خطأ التنزيل:\n{e}")

        threading.Thread(target=dl_worker, daemon=True).start()

    def _default_android_workflow(self):
        return """name: Build Android APK
on: [push]
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.10'
      - name: Install dependencies
        run: |
          sudo apt-get update
          sudo apt-get install -y build-essential git zip unzip openjdk-17-jdk autoconf libtool pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo6 cmake libffi-dev libssl-dev
          pip install --upgrade pip buildozer cython==0.29.36
      - name: Build APK with Buildozer
        run: buildozer -v android debug
      - name: Upload APK Artifact
        uses: actions/upload-artifact@v4
        with:
          name: app-apk
          path: bin/*.apk
"""


if __name__ == "__main__":
    BdzBuildApp().run()
