# هم‌کلاسی (Hamkelasi)

نام قبلی: VC Tracker. Formerly VC Tracker.

[دانلود آخرین نسخه / Download the latest version](https://github.com/avestaabd/vc-tracker/releases/latest) · اندروید (APK) و ویندوز (zip)

متن‌باز با مجوز MIT. Open source under the MIT license.

<div dir="rtl">

## فارسی

**هم‌کلاسی** برنامه‌ای برای اندروید و ویندوز است که کارهای درسی دانشجو را یک‌جا نشان می‌دهد:

- **تکالیف:** همه تکالیف و پروژه‌های سامانه VC (هر سامانه Moodle)، با مهلت، وضعیت تحویل و نمره؛ کارهای تحویل‌شده خودکار علامت می‌خورند.
- **گروه‌ها:** پیام‌های گروه‌ها و کانال‌های درس در تلگرام و بله، و برجسته‌شدن پیام‌های مهم (امتحان، مهلت، تمدید، لغو کلاس).
- **خلاصه هوشمند:** خلاصه روزانه به فارسی با Claude یا یک مدل محلی رایگان (Ollama)؛ مهلت‌ها همیشه مستقیم از VC می‌آیند.
- **ورود خودکار به کلاس:** ورود به کلاس آنلاین (Adobe Connect یا BigBlueButton) سر ساعت.
- **اعلان‌ها:** اعلان ویندوز برای مهلت‌های نزدیک و پیام‌های مهم.
- **تقویم:** تقویم شمسی با رویدادهای VC، مهلت‌ها، امتحان‌ها و کلاس‌ها؛ همگام با تقویم گوگل.
- **امتحان و نمره:** امتحان‌های پیش رو، نمره‌های VC و محاسبه معدل.
- **ظاهر:** حالت تیره، مشکی و روشن.

### نصب

1. [Python 3.11 یا جدیدتر](https://www.python.org/downloads/) را نصب کن و تیک «Add to PATH» را بزن.
2. [Google Chrome](https://www.google.com/chrome/) را نصب کن.
3. این پوشه را از حالت فشرده خارج کن. در همان پوشه PowerShell را باز کن و بنویس:
   ```
   powershell -ExecutionPolicy Bypass -File setup.ps1
   ```
4. برنامه **VC Tracker** را از دسکتاپ باز کن. صفحه **تنظیمات** خودش باز می‌شود:
   - آدرس سامانه VC دانشگاهت را وارد کن (مثلاً `https://vc.kntu.ac.ir`).
   - نام کاربری و رمز را وارد کن و «ذخیره» و بعد «آزمایش ورود» را بزن.
   - رمز فقط در Windows Credential Manager همین کامپیوتر ذخیره می‌شود.
5. «همگام‌سازی» را بزن. درس‌ها، تکالیف و کلاس‌های آنلاین خودکار پیدا می‌شوند.
6. **کلاس‌ها:** برای هر درس کلاس آنلاین، روزها و ساعت را انتخاب کن و «ذخیره برنامه» را بزن.
7. **گروه‌ها:** «ورود به تلگرام» یا «ورود به بله» را بزن و با گوشی QR را اسکن کن. بعد با «افزودن گفت‌وگو» نام گروه‌های درس را اضافه کن.

### نکته‌ها

- **روش ورود:** اگر دانشگاهت دکمه «حساب دانشگاهی» دارد، «خودکار» یا «صفحه حساب دانشگاهی» را انتخاب کن.
- **خلاصه هوشمند:** برای خلاصه رایگان، [Ollama](https://ollama.com) را نصب کن و یک بار `ollama pull qwen3.5:9b` را اجرا کن.
- **تلگرام:** ممکن است به VPN نیاز داشته باشد.
- **حریم خصوصی:** همه داده‌ها فقط روی کامپیوتر خودت می‌ماند (پوشه `data`).
- **متن‌باز:** کد برنامه همین‌جاست؛ می‌توانی ببینی رمزت کجا می‌رود (فقط به خود VC). مشکل یا پیشنهاد داشتی در بخش Issues بنویس.

### نسخه اندروید

فایل `VC-Tracker.apk` را روی گوشی باز کن و نصب را بزن (اگر پرسید، «نصب از منابع ناشناس» را برای همان برنامه اجازه بده). در تنظیمات برنامه آدرس VC، نام کاربری و رمز را وارد کن. برنامه بدون کامپیوتر کار می‌کند: هر ساعت همگام‌سازی می‌کند، قبل از مهلت‌ها و سر ساعت کلاس اعلان می‌دهد و با زدن روی اعلان وارد کلاس می‌شوی. پیام‌های تلگرام/بله و خلاصه هوشمند فقط در نسخه کامپیوتر هستند.

</div>

## English

**VC Tracker** is a Windows desktop app that puts a student's coursework in one place:

- **Assignments:** every assignment from any Moodle "VC" site, with due dates, submission status and grades. Submitted work is marked automatically.
- **Groups:** course groups and channels on Telegram and Bale, with important messages (exams, deadlines, extensions, cancellations) highlighted.
- **AI digest:** a daily summary in Farsi or English, using Claude or a free local model (Ollama). Deadlines always come straight from VC, never from the AI.
- **Class auto-join:** joins online classes (Adobe Connect or BigBlueButton) on schedule.
- **Notifications:** Windows notifications for close deadlines and important messages.

### Install

1. Install [Python 3.11+](https://www.python.org/downloads/) and tick "Add to PATH".
2. Install [Google Chrome](https://www.google.com/chrome/).
3. Unzip this folder, open PowerShell in it and run:
   ```
   powershell -ExecutionPolicy Bypass -File setup.ps1
   ```
4. Open **VC Tracker** from the desktop. Settings opens on first run:
   - Enter your university's VC address (e.g. `https://vc.kntu.ac.ir`).
   - Enter your username and password, then press **Save** and **Test login**.
   - The password is kept only in Windows Credential Manager on your PC.
5. Press **Sync now**. Your courses, assignments and online-class rooms are detected automatically.
6. **Classes:** pick each course's online room, days and start time, then press **Save schedule**.
7. **Groups:** press **Log in to Telegram** or **Log in to Bale** and scan the QR code with your phone. Then use **Add chat** to add your course groups.

### Android app

Open `VC-Tracker.apk` on the phone and tap Install (allow "install unknown apps" for the app you opened it from if asked). In Settings, enter your VC address, username and password. It works without a PC: it syncs every hour, notifies you before deadlines and at class time, and tapping the class notification joins the room. Telegram/Bale messages and the AI summary are desktop-only.

### Open source

VC Tracker is MIT-licensed, so anyone can read, change and share it. Report bugs or ideas under Issues; pull requests are welcome.

Releasing (maintainers): `python release.py 1.2 --fa "…" --en "…"` builds the APK and zip and publishes a GitHub release; installed apps notify users within about 6 hours.

### Files

| Path | What it is |
|---|---|
| `config.json` | Your settings. The app edits it; there's no need to touch it. |
| `groups.json` | The chats being tracked. |
| `data/` | Local database and browser profile. Private: never share it. |
| `assignments/` | One folder per assignment, with its brief and attachments. |
| `logs/` | Logs for troubleshooting. |

---

VC Tracker is an independent open-source project and is not affiliated with any university.
