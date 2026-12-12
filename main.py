import json
import os
import requests
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    HAS_ARABIC_SUPPORT = True
except ImportError:
    HAS_ARABIC_SUPPORT = False

SESSION_FILE = "user_session.json"
DEFAULT_REPO = "jaliloujalil1212-cmd/BdzBuildApp"
DEFAULT_WORKFLOW = "build_apk.yml"
DEFAULT_MODEL = "gemini-2.5-flash"

SYSTEM_INSTRUCTION = (
    "أنت مساعد ذكي مخصص حصراً لمهام بناء التطبيقات وهندسة البرمجيات وتوليد APKs عبر Termux و GitHub و Google AI Studio. "
    "ارفض أي طلب خارج نطاق بناء التطبيقات باختصار وتأدب. "
    "أجب بإيجاز على المتطلبات الأساسية، وقدم تفصيلاً معمارياً واضحاً ومنظماً، والتزم بدقة بالمكتبات والأدوات المناسبة لكل فئة."
)


def ar(text: str) -> str:
    if not text:
        return ""
    if not HAS_ARABIC_SUPPORT:
        return text
    lines = []
    for line in str(text).splitlines():
        has_ar = any("\u0600" <= ch <= "\u06FF" for ch in line)
        if has_ar:
            reshaped = arabic_reshaper.reshape(line)
            lines.append(get_display(reshaped))
        else:
            lines.append(line)
    return "\n".join(lines)


def load_session() -> dict:
    data = {
        "gemini_api_key": "",
        "github_token": "",
        "repo": DEFAULT_REPO,
        "workflow": DEFAULT_WORKFLOW,
        "model": DEFAULT_MODEL,
        "last_prompt": "",
    }
    if os.path.exists(SESSION_FILE):
        try:
            with open(SESSION_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                if isinstance(saved, dict):
                    data.update(saved)
        except Exception:
            pass
    return data


def save_session(data: dict) -> None:
    with open(SESSION_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def ask_gemini_app_architect(api_key: str, model: str, user_prompt: str) -> str:
    if not api_key.strip():
        return "يرجى إدخال مفتاح Google AI Studio (Gemini API Key) وحفظ الجلسة أولاً."

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model.strip()}:generateContent"
    headers = {
        "x-goog-api-key": api_key.strip(),
        "Content-Type": "application/json",
    }
    payload = {
        "system_instruction": {
            "parts": [{"text": SYSTEM_INSTRUCTION}]
        },
        "contents": [
            {
                "role": "user",
                "parts": [{"text": user_prompt.strip()}],
            }
        ],
        "generationConfig": {
            "temperature": 0.2,
        },
    }

    resp = requests.post(url, headers=headers, json=payload, timeout=45)
    resp.raise_for_status()
    body = resp.json()

    candidates = body.get("candidates", [])
    if not candidates:
        return "لم يتم استلام رد نصي من النموذج."

    parts = candidates[0].get("content", {}).get("parts", [])
    texts = [p.get("text", "") for p in parts if p.get("text")]
    return "\n".join(texts).strip() or "الرد فارغ."


def trigger_github_workflow(token: str, repo: str, workflow: str, ref: str = "main") -> str:
    if not token.strip():
        return "يرجى إدخال GitHub Token وحفظ الجلسة لتشغيل Workflow."

    url = f"https://api.github.com/repos/{repo.strip()}/actions/workflows/{workflow.strip()}/dispatches"
    headers = {
        "Authorization": f"Bearer {token.strip()}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    payload = {"ref": ref}

    resp = requests.post(url, headers=headers, json=payload, timeout=30)
    if resp.status_code in (201, 204):
        return f"تم إرسال طلب تشغيل البناء بنجاح على {repo} ({workflow})."
    return f"تعذر تشغيل Workflow (رمز {resp.status_code}): {resp.text}"


class BdzBuildRoot(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", padding=10, spacing=8, **kwargs)
        self.session = load_session()

        title_lbl = Label(
            text=ar("Bdz Build App — معمارية البناء والربط"),
            size_hint_y=None,
            height=38,
            bold=True,
        )
        self.add_widget(title_lbl)

        self.gemini_input = TextInput(
            text=self.session.get("gemini_api_key", ""),
            hint_text="Gemini API Key",
            password=True,
            multiline=False,
            size_hint_y=None,
            height=42,
        )
        self.add_widget(self.gemini_input)

        self.gh_token_input = TextInput(
            text=self.session.get("github_token", ""),
            hint_text="GitHub Token (workflow dispatch)",
            password=True,
            multiline=False,
            size_hint_y=None,
            height=42,
        )
        self.add_widget(self.gh_token_input)

        self.repo_input = TextInput(
            text=self.session.get("repo", DEFAULT_REPO),
            hint_text="owner/repo",
            multiline=False,
            size_hint_y=None,
            height=42,
        )
        self.add_widget(self.repo_input)

        self.prompt_input = TextInput(
            text=self.session.get("last_prompt", ""),
            hint_text=ar("اكتب متطلب بناء التطبيق هنا..."),
            multiline=True,
            size_hint_y=None,
            height=95,
        )
        self.add_widget(self.prompt_input)

        btns_row = BoxLayout(size_hint_y=None, height=44, spacing=6)

        save_btn = Button(text=ar("حفظ الجلسة"))
        save_btn.bind(on_press=self.on_save_session)
        btns_row.add_widget(save_btn)

        plan_btn = Button(text=ar("توليد المعمارية"))
        plan_btn.bind(on_press=self.on_generate_plan)
        btns_row.add_widget(plan_btn)

        build_btn = Button(text=ar("تشغيل بناء APK"))
        build_btn.bind(on_press=self.on_trigger_build)
        btns_row.add_widget(build_btn)

        self.add_widget(btns_row)

        self.output_label = Label(
            text=ar("جاهز. احفظ الجلسة ثم اطلب معمارية التطبيق أو شغّل بناء APK."),
            size_hint_y=None,
            halign="right",
            valign="top",
            text_size=(Window.width - 28, None),
        )
        self.output_label.bind(
            texture_size=lambda inst, val: setattr(inst, "height", max(val[1] + 20, 140))
        )
        Window.bind(
            width=lambda win, w: setattr(self.output_label, "text_size", (w - 28, None))
        )

        scroll = ScrollView(size_hint=(1, 1))
        scroll.add_widget(self.output_label)
        self.add_widget(scroll)

    def _collect_session(self) -> dict:
        return {
            "gemini_api_key": self.gemini_input.text.strip(),
            "github_token": self.gh_token_input.text.strip(),
            "repo": self.repo_input.text.strip() or DEFAULT_REPO,
            "workflow": self.session.get("workflow", DEFAULT_WORKFLOW),
            "model": self.session.get("model", DEFAULT_MODEL),
            "last_prompt": self.prompt_input.text.strip(),
        }

    def _set_output(self, text: str) -> None:
        self.output_label.text = ar(text)

    def on_save_session(self, _instance) -> None:
        self.session = self._collect_session()
        save_session(self.session)
        self._set_output(f"تم حفظ الجلسة محلياً في {SESSION_FILE}.")

    def on_generate_plan(self, _instance) -> None:
        self.session = self._collect_session()
        save_session(self.session)
        prompt = self.session.get("last_prompt", "")
        if not prompt:
            self._set_output("اكتب وصف التطبيق المطلوب بناؤه أولاً.")
            return

        self._set_output("جاري توليد المعمارية عبر Google AI Studio...")
        Clock.schedule_once(lambda dt: self._run_gemini(prompt), 0.05)

    def _run_gemini(self, prompt: str) -> None:
        try:
            reply = ask_gemini_app_architect(
                api_key=self.session.get("gemini_api_key", ""),
                model=self.session.get("model", DEFAULT_MODEL),
                user_prompt=prompt,
            )
            self._set_output(reply)
        except Exception as exc:
            self._set_output(f"خطأ أثناء الاتصال بـ Gemini:\n{exc}")

    def on_trigger_build(self, _instance) -> None:
        self.session = self._collect_session()
        save_session(self.session)
        self._set_output("جاري إرسال طلب بناء APK إلى GitHub Actions...")
        Clock.schedule_once(lambda dt: self._run_github_dispatch(), 0.05)

    def _run_github_dispatch(self) -> None:
        try:
            msg = trigger_github_workflow(
                token=self.session.get("github_token", ""),
                repo=self.session.get("repo", DEFAULT_REPO),
                workflow=self.session.get("workflow", DEFAULT_WORKFLOW),
                ref="main",
            )
            self._set_output(msg)
        except Exception as exc:
            self._set_output(f"خطأ أثناء تشغيل GitHub Workflow:\n{exc}")


class BdzBuildApp(App):
    title = "Bdz Build App"

    def build(self):
        return BdzBuildRoot()


if __name__ == "__main__":
    BdzBuildApp().run()
