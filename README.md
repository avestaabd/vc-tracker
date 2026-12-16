# هم‌کلاسی (Hamkelasi)

نام قبلی: VC Tracker. Formerly VC Tracker.

[دانلود آخرین نسخه / Download the latest version](https://github.com/avestaabd/vc-tracker/releases/latest) · اندروید، آیفون، ویندوز، مک و لینوکس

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

از [صفحه آخرین نسخه](https://github.com/avestaabd/vc-tracker/releases/latest) فایل دستگاهت را بگیر:

| دستگاه | فایل | نصب |
|---|---|---|
| اندروید | `Hamkelasi.apk` | فایل را باز کن و «نصب» را بزن. |
| آیفون و آیپد | [avestaabd.github.io/vc-tracker](https://avestaabd.github.io/vc-tracker/) | در Safari باز کن، دکمه اشتراک‌گذاری و بعد «Add to Home Screen» را بزن. اگر با «حساب دانشگاهی» وارد VC می‌شوی، کلید را از «اتصال آیفون» در برنامه کامپیوتر یا اندروید بگیر. |
| ویندوز | `Hamkelasi-Setup.exe` | اجرا کن و «Next» را بزن. ادمین لازم نیست. |
| مک (M1 و جدیدتر) | `Hamkelasi-mac-arm64.dmg` | باز کن و هم‌کلاسی را داخل Applications بکش. بار اول که مک گفت «Not Opened»، Done را بزن، بعد System Settings ← Privacy & Security ← پایین صفحه Open Anyway. یا در Terminal: `xattr -dr com.apple.quarantine /Applications/Hamkelasi.app` |
| مک (اینتل) | `Hamkelasi-mac-intel.dmg` | مثل بالا. |
| لینوکس | `Hamkelasi-x86_64.AppImage` | در ویژگی‌های فایل اجازه اجرا را بده و دوبار کلیک کن. روی اوبونتو و مینت آماده کار است. |

برای ورود خودکار به کلاس، Google Chrome یا Microsoft Edge را نصب داشته باش. بار اول برنامه دانشگاهت را می‌پرسد، با نام کاربری VC وارد می‌شوی (با فرم خود VC یا «حساب دانشگاهی») و درس‌ها، تکالیف و ساعت کلاس‌ها خودکار پیدا می‌شوند. رمز فقط روی همان دستگاه می‌ماند.

**گروه‌ها:** «ورود به تلگرام» یا «ورود به بله» را بزن و با گوشی QR را اسکن کن. بعد با «افزودن گفت‌وگو» گروه‌های درس را اضافه کن.

اجرا از کد (برای برنامه‌نویس‌ها): Python 3.11+ لازم است؛ در ویندوز `setup.ps1` و در مک و لینوکس `setup.sh` را اجرا کن.

### نکته‌ها

- **روش ورود:** اگر دانشگاهت دکمه «حساب دانشگاهی» دارد، «خودکار» یا «صفحه حساب دانشگاهی» را انتخاب کن.
- **خلاصه هوشمند:** برای خلاصه رایگان، [Ollama](https://ollama.com) را نصب کن و یک بار `ollama pull qwen3.5:9b` را اجرا کن.
- **تلگرام:** ممکن است به VPN نیاز داشته باشد.
- **حریم خصوصی:** همه داده‌ها فقط روی کامپیوتر خودت می‌ماند (پوشه `data`).
- **متن‌باز:** کد برنامه همین‌جاست؛ می‌توانی ببینی رمزت کجا می‌رود (فقط به خود VC). مشکل یا پیشنهاد داشتی در بخش Issues بنویس.

### نسخه اندروید

فایل `Hamkelasi.apk` را روی گوشی باز کن و نصب را بزن (اگر پرسید، «نصب از منابع ناشناس» را برای همان برنامه اجازه بده). در تنظیمات برنامه آدرس VC، نام کاربری و رمز را وارد کن. برنامه بدون کامپیوتر کار می‌کند: هر ساعت همگام‌سازی می‌کند، قبل از مهلت‌ها و سر ساعت کلاس اعلان می‌دهد و با زدن روی اعلان وارد کلاس می‌شوی. پیام‌های تلگرام/بله و خلاصه هوشمند فقط در نسخه کامپیوتر هستند.

</div>

## English

**VC Tracker** is a Windows desktop app that puts a student's coursework in one place:

- **Assignments:** every assignment from any Moodle "VC" site, with due dates, submission status and grades. Submitted work is marked automatically.
- **Groups:** course groups and channels on Telegram and Bale, with important messages (exams, deadlines, extensions, cancellations) highlighted.
- **AI digest:** a daily summary in Farsi or English, using Claude or a free local model (Ollama). Deadlines always come straight from VC, never from the AI.
- **Class auto-join:** joins online classes (Adobe Connect or BigBlueButton) on schedule.
- **Notifications:** Windows notifications for close deadlines and important messages.

### Install

Get the file for your device from the [latest release](https://github.com/avestaabd/vc-tracker/releases/latest):

| Device | File | How |
|---|---|---|
| Android | `Hamkelasi.apk` | Open it and tap Install. |
| iPhone and iPad | [avestaabd.github.io/vc-tracker](https://avestaabd.github.io/vc-tracker/) | Open it in Safari, tap Share, then Add to Home Screen. If you sign in to VC with the university account, get a key from Link iPhone in the desktop or Android app. |
| Windows | `Hamkelasi-Setup.exe` | Run it and click Next. No admin rights needed. |
| Mac (M1 and newer) | `Hamkelasi-mac-arm64.dmg` | Open it and drag Hamkelasi into Applications. The first time macOS says "Not Opened": click Done, then System Settings → Privacy & Security → Open Anyway at the bottom. Or in Terminal: `xattr -dr com.apple.quarantine /Applications/Hamkelasi.app` |
| Mac (Intel) | `Hamkelasi-mac-intel.dmg` | Same as above. |
| Linux | `Hamkelasi-x86_64.AppImage` | Allow it to run as a program in its properties, then double-click. Works out of the box on Ubuntu and Mint. |

Class auto-join needs Google Chrome or Microsoft Edge. On first launch the app asks for your university and VC login (VC's own form or the university account button) and finds your courses, assignments and class times by itself. The password stays on that device.

**Groups:** press **Log in to Telegram** or **Log in to Bale**, scan the QR code with your phone, then use **Add chat** to add your course groups.

Running from source: needs Python 3.11+; run `setup.ps1` on Windows or `setup.sh` on macOS/Linux.

### Android app

Open `Hamkelasi.apk` on the phone and tap Install (allow "install unknown apps" for the app you opened it from if asked). In Settings, enter your VC address, username and password. It works without a PC: it syncs every hour, notifies you before deadlines and at class time, and tapping the class notification joins the room. Telegram/Bale messages and the AI summary are desktop-only.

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
