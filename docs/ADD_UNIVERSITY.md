# Adding your university — `kntu/sites.json`

Hamkelasi works with any Moodle VC site out of the box. When a university's site needs a small
nudge — a different room-link pattern, a login page that isn't `/login/index.php` — it goes into
one small file: **`kntu/sites.json`**. No code, no build.

The bundled copy ships with the app and is refreshed once a day from this repository, so once
your entry is merged, every student's app (desktop and Android) picks it up automatically —
usually within a day, no app update needed.

## The file

A JSON object: each key is a university's host name (or a regular expression over host names),
each value is that university's profile. Every field is optional — add only what the site
actually needs. A stock-Moodle site needs nothing (the KNTU entry: one `notes` line, nothing
else).

```json
{
  "vc.kntu.ac.ir": {
    "notes": "K. N. Toosi University of Technology (KNTU) VC: stock Moodle 4 — the built-in room rules and schedule lookup cover it."
  },
  "^vadana\\d+\\.ec\\.iau\\.ir$": {
    "notes": "IAU (Vadana) e-learning sites: adobevc local-plugin rooms, class_info schedule tables and the custom /my/ dashboard badges.",
    "username_hint": "نام کاربری‌ات همون شماره دانشجوییه"
  }
}
```

**The key** is what students paste, minus `https://`. Use the exact host when one domain covers
the university (`vc.kntu.ac.ir`); use a regex when there are many subdomains —
`^vadana\d+\.ec\.iau\.ir$` matches `vadana01.ec.iau.ir`, `vadana12.ec.iau.ir`, … In JSON a
backslash is written `\\`.

**An exact key wins over a regex key, and a bad file is ignored entirely** — one wrong field
name or one trailing comma makes every entry in it stop working, in both apps. Run the check
below before you send.

## The fields

| Field | Type | What it does |
|---|---|---|
| `notes` | text | For maintainers, never shown to students. What the site is and why the entry exists. |
| `login_path` | text | The login page when it isn't Moodle's default `/login/index.php`. |
| `username_hint` | text | The one grey line under the username field in the setup wizard — what students type there (their student number, etc.). |
| `room_url_re` | text (regex) | An extra room-join URL pattern, added to the built-in rules. |
| `room_texts` | list of texts | Extra strong link texts that mean "open the room". |
| `schedule_selector` | text (CSS selector) | Where the class-schedule block lives when the built-in lookup can't find it. |

The Android app validates the same schema with the same rules, so an entry valid here is valid
there.

## Worked example: Vadana (IAU)

The second entry above is the whole thing for the Vadana sites (`vadana*.ec.iau.ir`):

- the key `^vadana\\d+\\.ec\\.iau\\.ir$` is a regex — one entry covers every Vadana campus
  address, with `\\d` (a digit) and `\\.` (a literal dot) being JSON's way of writing `\d` and `\.`;
- `notes` tells the next maintainer what the site is made of (adobevc rooms, `class_info`
  schedule tables);
- `username_hint` «نام کاربری‌ات همون شماره دانشجوییه» ("your username is your student number")
  appears as one grey line under the username field in the setup wizard — students stop typing
  their email there.

No `room_url_re` or `schedule_selector` is needed: the built-in room rules and schedule lookup
already cover these sites. Add a field only when a real student report says something doesn't work.

## Test it

From the repo root:

```
python -m kntu.doctor https://vc.example.ac.ir
```

Doctor answers, in order: does the site answer at all, is it a Moodle VC (and which version),
what does its login page offer (password / university account), and — when you have a saved
sign-in for it — which of the app's requests answer. Iranian sites often don't answer from
outside Iran; if it is unreachable for you but a student reaches it fine, that's okay, send
anyway.

Then check the file parses and your entry is picked up:

```
python -c "import json; from kntu import sites; print('OK' if sites.validate(json.load(open('kntu/sites.json', encoding='utf-8'))) is not None else 'BAD FILE')"
python -c "from kntu import sites; print(sites.profile_for('vadana01.ec.iau.ir'))"
```

The second command prints the profile the app would use for that host (the downloaded copy wins
over the bundled one; within a file, the exact host key wins over the regex).

## Send it as a pull request

1. Fork https://github.com/avestaabd/vc-tracker on GitHub.
2. Edit `kntu/sites.json` — one entry per university. JSON rules: no trailing commas, `\`
   doubled inside strings.
3. Commit and open a pull request against `main`. A student who can reach the site (or a
   maintainer with the VPN off) can test the real thing.
4. Merged = shipped: the daily refresh distributes it to every app.

---

# راهنمای فارسی

هم‌کلاسی با هر سایت VC (Moodle) کار می‌کنه. وقتی سایت یه دانشگاه به کمک نیاز داره — الگوی لینک
کلاس متفاوت، یا صفحه‌ی ورودی غیر از `/login/index.php` — توی همین یه فایل کوچیک ثبت می‌شه:
**`kntu/sites.json`**. نه کد، نه بیلد.

همین فایل با برنامه منتشر می‌شه و روزانه یک بار از مخزن به‌روز می‌شه؛ وقتی entry شما ادغام (merge)
بشه، برنامه‌ی همه‌ی دانشجوها (دسکتاپ و اندروید) خودش دریافتش می‌کنه — معمولاً زیر یه روز، بدون
نیاز به به‌روزرسانی برنامه.

## فایل

یه آبجکت JSON: هر کلید آدرس دامنه‌ی دانشگاه (یا یه عبارت باقاعده روی نام دامنه‌ها)، و هر مقدار
پروفایل همون دانشگاست. همه‌ی فیلدها اختیاری‌ان — فقط چیزی که سایت واقعاً لازم داره رو اضافه کن.
سایتی که Moodle معمولیه هیچی لازم نداره (همون entry مربوط به KNTU: فقط یه خط `notes`).

**کلید** همون چیزیه که دانشجو کپی می‌کنه، بدون `https://`. وقتی یه دامنه کل دانشگاه رو پوشش
می‌ده، همون دامنه‌ی دقیق رو بنویس (`vc.kntu.ac.ir`)؛ وقتی دامنه‌های زیادی وجود داره، یه عبارت
باقاعده بنویس — `^vadana\d+\.ec\.iau\.ir$` هم `vadana01.ec.iau.ir` و هم `vadana12.ec.iau.ir` و…
رو می‌گیره. توی JSON بک‌اسلش به‌صورت `\\` نوشته می‌شه.

**کلید دقیق بر کلید باقاعده اولویت داره، و فایل خراب کلاً نادیده گرفته می‌شه** — یه اسم فیلد
اشتباه یا یه ویرگول اضافه باعث می‌شه همه‌ی entryهای اون فایل (در هر دو برنامه) از کار بیفته. قبل
از ارسال، بررسی زیر رو اجرا کن.

## فیلدها

| فیلد | نوع | کارش |
|---|---|---|
| `notes` | متن | برای نگهدارنده‌ها؛ به دانشجو نمایش داده نمی‌شه. سایت چیه و چرا این entry هست. |
| `login_path` | متن | صفحه‌ی ورود وقتی پیش‌فرض Moodle (`/login/index.php`) نیست. |
| `username_hint` | متن | همون یه خط خاکستری زیر فیلد نام‌کاربری در مراحل ورود به VC — دانشجو چی‌جا رو بنویسه (شماره‌ی دانشجویی و…). |
| `room_url_re` | متن (عبارت باقاعده) | الگوی اضافه‌ی لینک پیوستن به کلاس، روی قوانین داخلی اضافه می‌شه. |
| `room_texts` | فهرست متن‌ها | متن‌های لینک قوی اضافه که معنی «کلاس رو باز کن» رو می‌دن. |
| `schedule_selector` | متن (CSS) | آدرس بلوک برنامه‌ی کلاس وقتی جست‌وجوی داخلی پیداش نمی‌کنه. |

برنامه‌ی اندروید هم همین ساختار را با همین قوانین بررسی می‌کنه، پس entryای که اینجا معتبره، اونجا
هم معتبره.

## نمونه‌ی کار‌شده: Vadana (دانشگاه امام خمینی)

entry دومِ بالا، کل کار سایت‌های Vadana (`vadana*.ec.iau.ir`) رو پوشش می‌ده:

- کلید `^vadana\\d+\\.ec\\.iau\\.ir$` یه عبارت باقاعده‌ست — با یه entry همه‌ی آدرس‌های Vadana
  پوشش داده می‌شه؛ `\\d` (یه رقم) و `\\.` (نقطه‌ی واقعی) روشِ نوشتنِ `\d` و `\.` توی JSONه؛
- `notes` به نگهدارنده‌ی بعدی می‌گه سایت از چه چیزهایی ساخته شده (لینک‌های کلاس adobevc،
  جدول‌های برنامه‌ی کلاس `class_info`)؛
- `username_hint` یعنی «نام کاربری‌ات همون شماره دانشجوییه» در مراحل ورود به VC، زیر فیلد
  نام‌کاربری، به‌صورت یه خط خاکستری نمایش داده می‌شه — دانشجوها دیگه اونجا ایمیلشون رو نمی‌نویسن.

هیچ `room_url_re` یا `schedule_selector` لازم نیست: قوانین داخلی کلاس و جست‌وجوی برنامه‌ی کلاس
از قبل همین سایت‌ها رو پوشش می‌دن. یه فیلد رو فقط وقتی اضافه کن که گزارش یه دانشجوی واقعی بگه
چیزی کار نمی‌کنه.

## تستش کن

از ریشه‌ی مخزن:

```
python -m kntu.doctor https://vc.example.ac.ir
```

Doctor به‌ترتیب جواب می‌ده: اصلاً سایت پاسخ می‌ده یا نه، Moodle VC هست یا نه (و چه نسخه‌ای)،
صفحه‌ی ورودش چی پیشنهاد می‌ده (رمز عبور / حساب دانشگاهی)، و — وقتی ورود ذخیره‌شده‌ای برای سایت
داری — کدوم درخواست‌های برنامه پاسخ می‌گیرن. سایت‌های ایرانی معمولاً از خارج ایران پاسخ نمی‌دن؛
اگه برای خودت باز نمی‌شه ولی دانشجوها باهاش کار می‌کنن، مشکلی نیست — بفرست.

بعد فایل رو چک کن که درست خوانده می‌شه و entry‌ت پیدا می‌شه:

```
python -c "import json; from kntu import sites; print('OK' if sites.validate(json.load(open('kntu/sites.json', encoding='utf-8'))) is not None else 'BAD FILE')"
python -c "from kntu import sites; print(sites.profile_for('vadana01.ec.iau.ir'))"
```

دستور دوم، همون پروفایلی رو چاپ می‌کنه که برنامه برای اون آدرس استفاده می‌کنه (نسخه‌ی دانلودشده
بر نسخه‌ی بسته‌شده اولویت داره؛ داخل هر فایل هم کلید دامنه‌ی دقیق بر عبارت باقاعده اولویت داره).

## به‌صورت pull request بفرست

1. روی GitHub یه fork از https://github.com/avestaabd/vc-tracker بساز.
2. `kntu/sites.json` رو ویرایش کن — برای هر دانشگاه یه entry. قواعد JSON: ویرگول اضافه ممنوع،
   `\` داخل رشته‌ها دوتایی.
3. commit کن و یه pull request به `main` بزن. دانشجویی که سایت رو باز می‌کنه (یا نگهدارنده با
   VPN خاموش) می‌تونه تست واقعی رو انجام بده.
4. ادغام شدن یعنی انتشار: به‌روزرسانی روزانه اون رو به همه‌ی برنامه‌ها می‌رسونه.