import os, threading
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.core.text import LabelBase
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import ScreenManager, Screen
import arabic_reshaper
from bidi.algorithm import get_display
try:
    from android.permissions import request_permissions
except Exception:
    def request_permissions(*a, **k): pass
import device as dv

# فونت فارسی سیستم اندروید
for _p in ('/system/fonts/NotoNaskhArabic-Regular.ttf', '/system/fonts/NotoNaskhArabicUI-Regular.ttf',
           '/system/fonts/DroidNaskh-Regular.ttf'):
    if os.path.exists(_p):
        LabelBase.register(name='Roboto', fn_regular=_p)
        break


def fa(s):
    return '\n'.join(get_display(arabic_reshaper.reshape(l)) for l in str(s).split('\n'))


class RLabel(Label):
    def __init__(self, text='', **kw):
        super().__init__(text=fa(text), halign='right', valign='middle', size_hint_y=None, **kw)
        self.bind(width=lambda *_: setattr(self, 'text_size', (self.width, None)))
        self.bind(texture_size=lambda *_: setattr(self, 'height', max(dp(36), self.texture_size[1] + dp(8))))


def popup(title, msg, yes=None):
    box = BoxLayout(orientation='vertical', padding=dp(10), spacing=dp(10))
    box.add_widget(RLabel(msg))
    row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
    p = Popup(title=fa(title), content=box, size_hint=(.9, .5))
    if yes:
        b1 = Button(text=fa('تأیید')); b1.bind(on_release=lambda *_: (p.dismiss(), yes()))
        row.add_widget(b1)
    b2 = Button(text=fa('انصراف' if yes else 'باشه')); b2.bind(on_release=p.dismiss)
    row.add_widget(b2); box.add_widget(row); p.open()


FEATURES = [
    ('storage', 'حافظه و فایل‌های زائد'), ('ram', 'رم و سرعت'), ('cpu', 'سلامت CPU'),
    ('battery', 'باتری'), ('gallery', 'گالری: خلاصه و فشرده‌سازی'),
    ('photos', 'گالری: اسکرین‌شات و تکراری‌ها'), ('files', 'مدیریت فایل‌ها'),
    ('downloads', 'دانلودها'), ('apps', 'پوشه‌بندی برنامه‌ها'),
]


class Home(Screen):
    def __init__(self, **kw):
        super().__init__(**kw)
        g = GridLayout(cols=1, spacing=dp(10), padding=dp(14), size_hint_y=None)
        g.bind(minimum_height=g.setter('height'))
        for kind, title in FEATURES:
            b = Button(text=fa(title), size_hint_y=None, height=dp(56))
            b.bind(on_release=lambda _, k=kind, t=title: self.manager.get_screen('scan').open(k, t))
            g.add_widget(b)
        sv = ScrollView(); sv.add_widget(g); self.add_widget(sv)


class ScanScreen(Screen):
    kind, items = '', []

    def __init__(self, **kw):
        super().__init__(**kw)
        root = BoxLayout(orientation='vertical', padding=dp(8), spacing=dp(6))
        self.title = RLabel('', bold=True)
        self.summary = RLabel('')
        s1 = ScrollView(size_hint_y=.3); s1.add_widget(self.summary)
        self.grid = GridLayout(cols=1, size_hint_y=None, spacing=dp(2))
        self.grid.bind(minimum_height=self.grid.setter('height'))
        s2 = ScrollView(); s2.add_widget(self.grid)
        self.bar = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(6))
        self.b_del = Button(text=fa('حذف')); self.b_del.bind(on_release=lambda *_: self.do_delete())
        self.b_comp = Button(text=fa('فشرده‌سازی')); self.b_comp.bind(on_release=lambda *_: self.do_compress())
        self.b_opt = Button(text=fa('بهینه‌سازی')); self.b_opt.bind(on_release=lambda *_: self.do_opt())
        back = Button(text=fa('بازگشت')); back.bind(on_release=lambda *_: setattr(self.manager, 'current', 'home'))
        pass
        for w in (self.title, s1, s2, self.bar): root.add_widget(w)
        self.add_widget(root)

    def open(self, kind, title):
        self.kind = kind; self.title.text = fa(title)
        has = kind in ('storage', 'gallery', 'photos', 'files', 'downloads')
        self.bar.clear_widgets()
        if has: self.bar.add_widget(self.b_del)
        if kind in ('gallery', 'photos', 'files', 'downloads'): self.bar.add_widget(self.b_comp)
        if kind in ('ram', 'cpu', 'battery', 'storage'): self.bar.add_widget(self.b_opt)
        back = Button(text=fa('بازگشت')); back.bind(on_release=lambda *_: setattr(self.manager, 'current', 'home'))
        self.bar.add_widget(back)
        self.manager.current = 'scan'; self.reload()

    def reload(self):
        self.summary.text = fa('در حال بررسی...'); self.grid.clear_widgets()
        def work():
            try: s, its = dv.scan(self.kind)
            except Exception as e: s, its = f'خطا: {e}', []
            Clock.schedule_once(lambda dt: self.show(s, its))
        threading.Thread(target=work, daemon=True).start()

    def show(self, s, its):
        self.summary.text = fa(s); self.items = its; self.grid.clear_widgets()
        for it in its:
            row = BoxLayout(size_hint_y=None, height=dp(56))
            cb = CheckBox(size_hint_x=None, width=dp(44)); it['cb'] = cb
            row.add_widget(cb)
            row.add_widget(RLabel(f'{it["title"]}\n{dv.fmt(it["size"])}  {it["path"][-40:]}', font_size='12sp'))
            self.grid.add_widget(row)

    def picked(self):
        sel = [i for i in self.items if i['cb'].active]
        if not sel: popup('', 'ابتدا موردی را انتخاب کنید.')
        return sel

    def do_delete(self):
        sel = self.picked()
        if not sel: return
        def go():
            if self.kind in ('gallery', 'photos'):
                dv.delete_media(sel, lambda ok: self.reload())
            else:
                popup('نتیجه', f'{dv.delete_files(sel)} فایل حذف شد.'); self.reload()
        popup('تأیید حذف', f'{len(sel)} مورد ({dv.fmt(sum(i["size"] for i in sel))}) برای همیشه حذف شود؟', go)

    def do_compress(self):
        sel = self.picked()
        if not sel: return
        def go():
            def work():
                if self.kind in ('gallery', 'photos'):
                    saved = dv.compress_images(sel)
                    msg = f'نسخهٔ فشرده در Pictures/Compressed ذخیره شد. صرفه‌جویی: {dv.fmt(saved)}\n(ویدیو فشرده نمی‌شود.)\nاصل‌ها حذف شوند؟'
                    after = lambda: dv.delete_media([i for i in sel if not i['video']], lambda ok: self.reload())
                else:
                    msg = f'آرشیو ساخته شد:\n{dv.zip_files(sel)}\nفایل‌های اصلی حذف شوند؟'
                    after = lambda: (dv.delete_files(sel), self.reload())
                Clock.schedule_once(lambda dt: popup('نتیجه', msg, after))
            threading.Thread(target=work, daemon=True).start()
        popup('تأیید فشرده‌سازی', f'{len(sel)} مورد فشرده شود؟ فایل‌های اصلی دست‌نخورده می‌مانند.', go)

    def do_opt(self):
        popup('تأیید', 'بهینه‌سازی انجام شود؟', lambda: (popup('نتیجه', dv.optimize(self.kind)), self.reload()))


class CleanerApp(App):
    def on_pause(self):
        return True  # جلوگیری از بسته/باز شدن برنامه هنگام نمایش پنجرهٔ مجوز

    def on_resume(self):
        pass

    def build(self):
        sm = ScreenManager()
        sm.add_widget(Home(name='home')); sm.add_widget(ScanScreen(name='scan'))
        def ask(dt):
            try:
                request_permissions(['android.permission.READ_EXTERNAL_STORAGE', 'android.permission.WRITE_EXTERNAL_STORAGE',
                                     'android.permission.READ_MEDIA_IMAGES', 'android.permission.READ_MEDIA_VIDEO'])
            except Exception:
                pass
        Clock.schedule_once(ask, 2)
        Clock.schedule_once(lambda dt: None if dv.has_all_files() else popup(
            'دسترسی فایل‌ها', 'برای مدیریت فایل‌ها و دانلودها دسترسی «همهٔ فایل‌ها» لازم است. هیچ فایلی بدون تأیید شما حذف نمی‌شود.',
            dv.open_all_files_settings), 4)
        return sm


CleanerApp().run()
