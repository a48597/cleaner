"""دسترسی به APIهای اندروید با pyjnius + منطق اسکن/حذف/فشرده‌سازی"""
import os, shutil, time, zipfile
from jnius import autoclass, cast
from android import activity
from kivy.clock import Clock

PA = autoclass('org.kivy.android.PythonActivity')
act = None
try:
    from android import mActivity as act  # Pydroid
except Exception:
    act = None
if act is None:
    act = PA.mActivity  # python-for-android / Buildozer
Context = autoclass('android.content.Context')
Intent = autoclass('android.content.Intent')
IntentFilter = autoclass('android.content.IntentFilter')
Uri = autoclass('android.net.Uri')
Env = autoclass('android.os.Environment')
SDK = autoclass('android.os.Build$VERSION').SDK_INT
MediaStore = autoclass('android.provider.MediaStore')
ContentUris = autoclass('android.content.ContentUris')
Settings = autoclass('android.provider.Settings')

ROOT = Env.getExternalStorageDirectory().getAbsolutePath()
DOWNLOADS = os.path.join(ROOT, 'Download')
JUNK_EXT = ('.tmp', '.log', '.bak', '.temp', '.cache', '.old', '.apk')
IMG_URI = autoclass('android.provider.MediaStore$Images$Media').EXTERNAL_CONTENT_URI
VID_URI = autoclass('android.provider.MediaStore$Video$Media').EXTERNAL_CONTENT_URI


def fmt(b):
    v = float(b)
    for u in ('B', 'KB', 'MB', 'GB'):
        if v < 1024 or u == 'GB':
            return f'{v:.1f} {u}'
        v /= 1024


def service(name, cls):
    return cast(cls, act.getSystemService(name))


# ---------- مجوزها ----------
def has_all_files():
    return SDK < 30 or Env.isExternalStorageManager()


def open_all_files_settings():
    i = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
               Uri.parse('package:' + act.getPackageName()))
    act.startActivity(i)


# ---------- اطلاعات سیستم ----------
def ram_info():
    am = service(Context.ACTIVITY_SERVICE, 'android.app.ActivityManager')
    mi = autoclass('android.app.ActivityManager$MemoryInfo')()
    am.getMemoryInfo(mi)
    used = mi.totalMem - mi.availMem
    return (f'رم کل: {fmt(mi.totalMem)}\nرم آزاد: {fmt(mi.availMem)}\n'
            f'رم مصرفی: {fmt(used)} ({used * 100 // mi.totalMem}%)\n'
            f'کمبود حافظه: {"بله" if mi.lowMemory else "خیر"}')


def _battery_intent():
    return act.registerReceiver(None, IntentFilter(Intent.ACTION_BATTERY_CHANGED))


def cpu_info():
    temp = _battery_intent().getIntExtra('temperature', 0) / 10.0
    thermal = 'نامشخص'
    if SDK >= 29:
        pm = service(Context.POWER_SERVICE, 'android.os.PowerManager')
        thermal = str(pm.getCurrentThermalStatus())  # 0=عادی ... 3=شدید
    hot = temp >= 45 or (thermal.isdigit() and int(thermal) >= 3)
    verdict = '⚠ دستگاه داغ است؛ برنامه‌های سنگین را ببندید.' if hot else '✓ دمای دستگاه عادی است.'
    return (f'تعداد هسته: {os.cpu_count()}\nوضعیت حرارتی (۰ تا ۶): {thermal}\n'
            f'دمای باتری: {temp:.1f} C\n{verdict}')


def battery_info():
    b = _battery_intent()
    level = b.getIntExtra('level', -1) * 100 // max(1, b.getIntExtra('scale', 100))
    health = {2: 'سالم', 3: 'داغ‌شده', 4: 'خراب', 5: 'ولتاژ بالا', 7: 'سرد'}.get(b.getIntExtra('health', 1), 'نامشخص')
    pm = service(Context.POWER_SERVICE, 'android.os.PowerManager')
    return (f'شارژ: {level}% {"(در حال شارژ)" if b.getIntExtra("plugged", 0) else ""}\n'
            f'سلامت باتری: {health}\nدما: {b.getIntExtra("temperature", 0) / 10:.1f} C\n'
            f'ولتاژ: {b.getIntExtra("voltage", 0)} mV\n'
            f'حالت ذخیره باتری: {"روشن" if pm.isPowerSaveMode() else "خاموش"}')


def app_groups():
    pm = act.getPackageManager()
    apps = pm.getInstalledApplications(0)
    names = {0: 'بازی', 1: 'موسیقی', 2: 'ویدیو', 3: 'عکس', 4: 'اجتماعی', 5: 'خبر', 6: 'نقشه', 7: 'کار و بهره‌وری'}
    groups = {}
    for i in range(apps.size()):
        a = apps.get(i)
        if pm.getLaunchIntentForPackage(a.packageName) is None:
            continue
        groups.setdefault(names.get(a.category, 'سایر'), []).append(a.loadLabel(pm).toString())
    out = ['پیشنهاد پوشه‌بندی برنامه‌ها:']
    for k, v in sorted(groups.items(), key=lambda x: -len(x[1])):
        out.append(f'\n[{k}] ({len(v)}): ' + '، '.join(v[:12]))
    out.append('\nاندروید به برنامه‌های عادی اجازهٔ تغییر پوشه‌های صفحهٔ اصلی را نمی‌دهد؛ گروه‌بندی را در لانچر دستی بسازید.')
    return '\n'.join(out)


# ---------- اسکن ----------
def walk(root, depth=0):
    if depth > 6:
        return
    try:
        entries = list(os.scandir(root))
    except Exception:
        return
    for e in entries:
        try:
            if e.is_file(follow_symlinks=False):
                yield e.path, e.stat().st_size
            elif e.is_dir(follow_symlinks=False) and e.name != 'Android':
                yield from walk(e.path, depth + 1)
        except Exception:
            pass


def file_items(root, pred, limit):
    its = [dict(title=os.path.basename(p), path=p, size=s) for p, s in walk(root) if pred(p, s)]
    its.sort(key=lambda x: -x['size'])
    return its[:limit]


def query_media(uri, video):
    cr = act.getContentResolver()
    c = cr.query(uri, ['_id', '_display_name', '_size', 'relative_path', '_data'], None, None, '_size DESC')
    out = []
    while c.moveToNext():
        out.append(dict(id=c.getLong(0), title=c.getString(1) or '', size=c.getLong(2),
                        path=c.getString(3) or '', file=c.getString(4) or '', video=video))
    c.close()
    return out


def scan(kind):
    if kind == 'ram': return ram_info(), []
    if kind == 'cpu': return cpu_info(), []
    if kind == 'battery': return battery_info(), []
    if kind == 'apps': return app_groups(), []
    if kind == 'storage':
        t, u, f = shutil.disk_usage(ROOT)
        its = file_items(ROOT, lambda p, s: p.lower().endswith(JUNK_EXT), 200)
        return (f'حافظه کل: {fmt(t)}\nآزاد: {fmt(f)}\nمصرفی: {fmt(u)}\n\n'
                f'فایل‌های زائد (tmp/log/bak/apk): {len(its)} مورد، {fmt(sum(i["size"] for i in its))}'), its
    if kind == 'files':
        its = file_items(ROOT, lambda p, s: s > 20 * 1024 * 1024, 200)
        return f'فایل‌های بزرگ‌تر از ۲۰ مگابایت: {len(its)} مورد، {fmt(sum(i["size"] for i in its))}', its
    if kind == 'downloads':
        its = file_items(DOWNLOADS, lambda p, s: True, 300)
        return f'دانلودها: {len(its)} فایل، {fmt(sum(i["size"] for i in its))}', its
    if kind == 'gallery':
        im, vd = query_media(IMG_URI, False), query_media(VID_URI, True)
        top = sorted(im[:40] + vd[:20], key=lambda x: -x['size'])
        return (f'عکس‌ها: {len(im)} عدد، {fmt(sum(i["size"] for i in im))}\n'
                f'ویدیوها: {len(vd)} عدد، {fmt(sum(i["size"] for i in vd))}\n\nحجیم‌ترین‌ها:'), top
    if kind == 'photos':
        im = query_media(IMG_URI, False)
        shots = [i for i in im if 'screenshots' in i['path'].lower()]
        seen, dups = set(), []
        for i in im:
            if i['size'] in seen: dups.append(i)
            seen.add(i['size'])
        allx = {i['id']: i for i in shots + dups}.values()
        allx = sorted(allx, key=lambda x: -x['size'])
        return (f'اسکرین‌شات: {len(shots)}\nتکراری احتمالی (هم‌اندازه): {len(dups)}\n'
                f'مجموع: {fmt(sum(i["size"] for i in allx))}'), list(allx)
    return '', []


# ---------- عملیات (فقط بعد از تأیید کاربر صدا زده می‌شوند) ----------
_cb = None


def _on_result(req, res, intent):
    if req == 1001 and _cb:
        Clock.schedule_once(lambda dt: _cb(res == -1))


try:
    activity.bind(on_activity_result=_on_result)
    HAS_RESULT = True
except Exception:  # مثلاً در Pydroid
    HAS_RESULT = False


def _media_uri(i):
    return ContentUris.withAppendedId(VID_URI if i['video'] else IMG_URI, i['id'])


def delete_media(items, cb):
    global _cb
    _cb = cb
    cr = act.getContentResolver()
    if SDK >= 30:
        al = autoclass('java.util.ArrayList')()
        for i in items:
            al.add(_media_uri(i))
        pi = MediaStore.createDeleteRequest(cr, al)
        act.startIntentSenderForResult(pi.getIntentSender(), 1001, None, 0, 0, 0)
        if not HAS_RESULT:
            Clock.schedule_once(lambda dt: cb(True), 8)
    else:
        for i in items:
            try: cr.delete(_media_uri(i), None, None)
            except Exception: pass
        cb(True)


def delete_files(items):
    n = 0
    for i in items:
        try: os.remove(i['path']); n += 1
        except Exception: pass
    return n


def zip_files(items):
    out = os.path.join(DOWNLOADS, time.strftime('SmartCleaner_%Y%m%d_%H%M.zip'))
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for i in items:
            try: z.write(i['path'], i['title'])
            except Exception: pass
    return out


def compress_images(items):
    from PIL import Image, ImageOps
    saved, outdir = 0, os.path.join(ROOT, 'Pictures', 'Compressed')
    os.makedirs(outdir, exist_ok=True)
    new = []
    for i in items:
        if i['video'] or not i['file']:
            continue
        try:
            im = ImageOps.exif_transpose(Image.open(i['file'])).convert('RGB')
            im.thumbnail((2048, 2048))
            dst = os.path.join(outdir, 'c_' + os.path.splitext(i['title'])[0] + '.jpg')
            im.save(dst, 'JPEG', quality=75, optimize=True)
            if os.path.getsize(dst) >= i['size']:
                os.remove(dst); continue
            saved += i['size'] - os.path.getsize(dst); new.append(dst)
        except Exception:
            pass
    if new:
        autoclass('android.media.MediaScannerConnection').scanFile(act, new, None, None)
    return saved


def optimize(kind):
    if kind in ('ram', 'cpu'):
        am = service(Context.ACTIVITY_SERVICE, 'android.app.ActivityManager')
        pm = act.getPackageManager()
        apps, n = pm.getInstalledApplications(0), 0
        flag = autoclass('android.content.pm.ApplicationInfo').FLAG_SYSTEM
        for k in range(apps.size()):
            a = apps.get(k)
            if a.flags & flag or a.packageName == act.getPackageName():
                continue
            am.killBackgroundProcesses(a.packageName); n += 1
        return f'پردازش‌های پس‌زمینهٔ {n} برنامه بسته شد (اندروید ممکن است برخی را دوباره اجرا کند).'
    if kind == 'battery':
        act.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
        return 'تنظیمات بهینه‌سازی باتری باز شد؛ برنامه‌های پرمصرف را محدود کنید.'
    if kind == 'storage':
        shutil.rmtree(act.getCacheDir().getAbsolutePath(), ignore_errors=True)
        return 'کش خود برنامه پاک شد.'
    return ''
