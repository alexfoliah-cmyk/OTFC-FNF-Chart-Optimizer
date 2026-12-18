import os
import sys
import re
import json as _stdlib_json
import math
import time
import shutil
import ctypes
import threading
import subprocess
import traceback
from datetime import datetime

if os.name == "nt":
    import msvcrt
    import winreg
else:
    msvcrt = None
    winreg = None

# Быстрый JSON-движок: приоритет meteorjson (исправленный форк) -> orjson -> stdlib json
_fast_json = None
JSON_ENGINE = "stdlib json"
try:
    import meteorjson as _fast_json
    JSON_ENGINE = f"meteorjson {getattr(_fast_json, '__version__', '')}".strip()
except ImportError:
    try:
        import orjson as _fast_json
        JSON_ENGINE = f"orjson {getattr(_fast_json, '__version__', '')}".strip()
    except ImportError:
        _fast_json = None

try:
    import tkinter as tk
    from tkinter import messagebox
    TK_OK = True
except Exception:
    tk = None
    messagebox = None
    TK_OK = False


def _safe_stdout(text):
    try:
        sys.stdout.write(text)
        sys.stdout.flush()
    except Exception:
        try:
            enc = getattr(sys.stdout, "encoding", None) or "ascii"
            sys.stdout.write(text.encode(enc, errors="replace").decode(enc, errors="replace"))
            sys.stdout.flush()
        except Exception:
            pass


def _restore_console():
    _safe_stdout("\033[?25h\033[0m")


def wait_any_key(prompt="\n  Press any key / Нажмите любую клавишу..."):
    _restore_console()
    _safe_stdout(prompt)
    try:
        if msvcrt is not None:
            while msvcrt.kbhit():
                msvcrt.getwch()
            k = msvcrt.getwch()
            if k in ("\x00", "\xe0"):
                msvcrt.getwch()
            _safe_stdout("\n")
            return
    except Exception:
        pass
    try:
        if os.name == "nt":
            with open("CONIN$", "r", encoding="utf-8", errors="ignore") as con:
                con.readline()
            return
    except Exception:
        pass
    try:
        input()
    except Exception:
        if os.name == "nt":
            os.system("pause >nul 2>&1")


class _SafeTextWrapper:
    def __init__(self, stream):
        self._stream = stream

    def write(self, data):
        try:
            return self._stream.write(data)
        except UnicodeEncodeError:
            enc = getattr(self._stream, "encoding", None) or "utf-8"
            return self._stream.write(data.encode(enc, errors="replace").decode(enc, errors="replace"))

    def flush(self):
        return self._stream.flush()

    def __getattr__(self, name):
        return getattr(self._stream, name)


def setup_console():
    if os.name == "nt":
        os.system("")
        try:
            k32 = ctypes.windll.kernel32
            k32.SetConsoleOutputCP(65001)
            k32.SetConsoleCP(65001)
            for sid in (-11, -12):
                h = k32.GetStdHandle(sid)
                if h and h != -1:
                    mode = ctypes.c_ulong()
                    if k32.GetConsoleMode(h, ctypes.byref(mode)):
                        k32.SetConsoleMode(h, mode.value | 0x0001 | 0x0004)
        except Exception:
            pass

    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is None:
            continue
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                setattr(sys, name, _SafeTextWrapper(stream))
        else:
            setattr(sys, name, _SafeTextWrapper(stream))


def _ensure_cmd_size():
    if os.name == "nt" and not os.environ.get("WT_SESSION") and not os.environ.get("TERM_PROGRAM"):
        try:
            ts = shutil.get_terminal_size((126, 46))
            if ts.columns < 124 or ts.lines < 44:
                os.system(f"mode con: cols={max(126, ts.columns)} lines={max(46, ts.lines)} >nul 2>&1")
        except Exception:
            os.system("mode con: cols=126 lines=46 >nul 2>&1")


def _set_console_visible(visible):
    if os.name != "nt":
        return
    try:
        k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
        hwnd = k32.GetConsoleWindow()
        if not hwnd:
            return
        if visible:
            u32.ShowWindow(hwnd, 5)
            u32.SetForegroundWindow(hwnd)
        else:
            pids = (ctypes.c_uint * 4)()
            cnt = k32.GetConsoleProcessList(pids, 4)
            if 0 < cnt <= 2:
                u32.ShowWindow(hwnd, 0)
    except Exception:
        pass


def run_studio():
    def _jloads(data):
        if isinstance(data, (bytes, bytearray)):
            if data.startswith(b"\xef\xbb\xbf"):
                data = data[3:]
        elif isinstance(data, str) and data.startswith("\ufeff"):
            data = data[1:]
        if _fast_json is not None:
            return _fast_json.loads(data)
        return _stdlib_json.loads(data)

    def _jdumps_bytes(obj, pretty=False):
        if _fast_json is not None:
            try:
                return _fast_json.dumps(obj, option=_fast_json.OPT_INDENT_2) if pretty else _fast_json.dumps(obj)
            except TypeError:
                pass
        if pretty:
            return _stdlib_json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
        return _stdlib_json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    _NEG_INF = float("-inf")
    VERSION_TAG = "BETA 6"
    ANIM_TARGET_MB = 100
    PRESET_FILENAME = "otfc.preset"
    GLOBAL_EXEMPT_BYTES = 10 * 1024 * 1024

    ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
    SEC_END_RE = re.compile(r"\]\s*\]")
    NESTED_BRACKET_RE = re.compile(r"\[[^\]]*\[")
    WS_DEL_TRANS = str.maketrans("", "", " \t\r\n")
    SPINNER = ("▖", "▘", "▝", "▗")
    PULSE_DOTS = ("◇", "◈", "◆", "◈")
    SUB_BLOCKS = " ▏▎▍▌▋▊▉█"
    SPARK_BARS = "▁▂▃▄▅▆▇█"

    # ---------- ЯЗЫКИ FNF SPAM COMMUNITY + РУССКИЙ ----------

    LANG_ORDER = ("ru", "en", "es", "pt", "id")
    LANG_LABELS = {"ru": "RU Русский", "en": "EN English", "es": "ES Español", "pt": "PT Português", "id": "ID Indonesia"}

    LANG_DATA = {
        "ru": {
            "init": "ИНИЦИАЛИЗАЦИЯ OTFC", "hw_diag": "ДИАГНОСТИКА СИСТЕМЫ И ДИСКА",
            "anim_pool": "Пул анимаций", "stage": "Этап", "progress": "Прогресс", "disk": "ДИСК", "ram": "ОЗУ", "dir": "ПАПКА",
            "mode_hdr": "РЕЖИМ ОПТИМИЗАЦИИ [1..8]", "params_hdr": "ПАРАМЕТРЫ ОБРАБОТКИ И ОЗУ",
            "cols_hint": "2 колонки • клавиши в [ ]", "files_hdr": "ФАЙЛЫ ЧАРТА (.JSON)",
            "selected": "Выбрано", "total_json": "Всего JSON", "no_json": "В папке не найдено .json файлов.",
            "on": "ВКЛ", "off": "ВЫКЛ", "on_bal": "ВКЛ (баланс)", "saved": "сохранён", "not_saved": "нет",
            "p_anti": "Анти-краш спама", "p_fin": "Умный финал 30%", "p_sus": "Сустейны",
            "p_ign": "Игнор event(s)", "p_bak": "Бэкапы (.bak)", "p_ram": "Профиль ОЗУ",
            "p_theme": "Тема", "p_lang": "Язык", "o_input": "[O]", "notes_w": "нот", "notes_cap": "НОТ",
            "preset_1_s": "3.3M/ФАЙЛ", "preset_1_n": "1. ЛИМИТ 3 300 000 НОТ/ФАЙЛ", "preset_1_d": "Редкие ноты >=12мс защищены на 100%; режет плотный спам до 3.3M.",
            "preset_2_s": "ОБЩИЙ [D]", "preset_2_n": "2. ОБЩИЙ ЛИМИТ НА ВСЕ ФАЙЛЫ [D]", "preset_2_d": "Делит бюджет на файлы >=10 МБ (<10 МБ не режет) + умный перелив.",
            "preset_3_s": "0.5мс", "preset_3_n": "3. УЛЬТРА-СПАМ (0.5 мс | ~8 000 н/с)", "preset_3_d": "Для сверхплотных спам-чартов: убирает микро-дубли <0.5мс.",
            "preset_4_s": "1.2мс", "preset_4_n": "4. РЕНДЕР ПРО (1.2 мс | ~3 300 н/с)", "preset_4_d": "Золотой стандарт для H-Slice+JS / видеорендера без вылетов.",
            "preset_5_s": "15мс", "preset_5_n": "5. ИГРОВОЙ ЛАЙТ (15.0 мс | ~260 н/с)", "preset_5_d": "Оптимизирует песни 35K–300K нот: убирает неиграбельный спам.",
            "preset_6_s": "СРЕЗ -50%", "preset_6_n": "6. УМНОЕ СЖАТИЕ -50% (Вдвое меньше)", "preset_6_d": "Уменьшает любой чарт ровно вдвое, защищая ноты >=12мс.",
            "preset_7_s": "ЧИСТКА", "preset_7_n": "7. ЧИСТКА JSON (0.0 мс | 100% нот)", "preset_7_d": "Не удаляет ноты, только сжимает пробелы через быстрый JSON.",
            "preset_8_s": "СВОЙ [C]", "preset_8_n": "8. СВОЯ НАСТРОЙКА [C] / [M]", "preset_8_d": "Точный лимит нот (35k / 3.5m), % сжатия, н/с или шаг в мс.",
            "sus_0": "ВЫКЛ (оригинал)", "sus_1": "МИКРО <50мс -> 0", "sus_2": "ВСЕ ХВОСТЫ -> 0",
            "bar_actions": "[Enter] ЗАПУСК [Space] Выбрать [A/X] Все [D] Пул [V] Скан [I] Инсп. [F] Язык [Z] GUI Окно [?] Помощь [Q] Выход",
            "tag_ok": "OK", "tag_warn": "ВНИМАНИЕ", "tag_err": "ОШИБКА", "tag_info": "ОТКЛИК",
            "ready_msg": "OTFC {v} готов! Движок: {je} • {mb} МБ анимации.",
            "preset_loaded": "Загружен пресет из папки ({f})",
            "bot_hdr": "ЧАТ-БОТ OTFC • LIVE", "cat_est": "~оценка", "cat_exact": "точно",
            "bot_typing": "бот анализирует...", "bot_online": "в сети",
            "bot_hello": "Привет! Я бот OTFC {v} ({je}). Сжатие теперь в 5–10 раз быстрее!",
            "bot_empty": "В папке пусто. Закинь .json файлы чартов рядом со мной!",
            "bot_chill": "Спокойный трек (~{n:,} нот). Можно почистить JSON [7] или сжать вдвое [6].",
            "bot_act": "Уже веселее — {n:,} нот! Для обычных песен подойдёт [5] 15мс или [6] -50%.",
            "bot_nerv": "Ого, {n:,} нот! Спам густеет. Обычные >=12мс сохраню полностью!",
            "bot_heavy_1": "Ну, очень тяжёленькая песня... Целых {n:,} нот!",
            "bot_heavy_2": "H-Slice+JS тут вспотеет. Советую [1] 3.3M или [4] 1.2мс + Анти-краш [G]!",
            "bot_end_1": "Это конец!! Тут больше 17 миллионов нот ({n:,})!!",
            "bot_end_2": "Движок сгорит при загрузке! Срочно врубай [1] 3.3M или [2] Общий пул!",
            "bot_scan_1": "Читаю структуру чарта на турбо-парсере, считаю обычные ноты и спам...",
            "bot_phase_2": "Калибрую порог мс и двухзонный баланс: спокойные места под защитой!",
            "bot_phase_3": "Сохраняю оптимизированный JSON в бинарном потоке!",
            "bot_win_1": "Готово! Срезано {cut:,} спам-нот ({pct:.1f}%). Теперь пойдёт плавно!",
            "bot_win_2": "Оригинал сохранён в .bak (откат по [R])!", "bot_win_nobak": "Записано напрямую (без .bak).",
            "bot_zero": "Удалено 0 нот — лимит мягче этого чарта. Попробуй [5], [6] -50%, [D] или [C]!",
            "bot_tip_1": "Совет: в меню тем есть Белая, Летняя, Зимняя, Осенняя и Весенняя темы!",
            "bot_tip_2": "Поддерживаю Psych / H-Slice+JS, FNF V-Slice и Codename Engine!",
            "bot_tip_3": "Можно переключаться между Оконным режимом (GUI) и CMD в один клик!",
            "bot_lang": "Перешёл на русский! Чат-бот готов.",
            "queue": "ОЧЕРЕДЬ", "elapsed": "Прошло", "total_prog": "Общий прогресс", "file": "ФАЙЛ",
            "speed": "Скорость", "ratio": "Сжатие", "notes_lbl": "Ноты", "done": "ЗАВЕРШЕНО",
            "summary_title": "ОПТИМИЗАЦИЯ ЗАВЕРШЕНА", "summary_card": "ИТОГОВЫЙ ОТЧЁТ OTFC",
            "files_cnt": "Файлов", "size_lbl": "Размер", "cut_lbl": "Удалено нот", "details": "ДЕТАЛИ ПО ФАЙЛАМ",
            "back_hint": "[Enter / Space] Вернуться в меню   [Q / Esc] Выйти",
            "zero_notes": "⚠ В файле не найдено нот FNF (sectionNotes / V-Slice / Codename).",
            "zero_cut": "ℹ Удалено 0 нот: лимит мягче файла. Жмите [5], [6] -50%, [D] или [C]!",
            "lang_sw": "Язык -> {l}", "any_key": "Нажмите любую клавишу для возврата...",
            "gui_run": "▶ ЗАПУСТИТЬ ОПТИМИЗАЦИЮ", "gui_all": "Все", "gui_no_ev": "Без event",
            "gui_scan": "Скан папки", "gui_insp": "Инспектор", "gui_bak": ".bak Менеджер",
            "gui_cmd": ">_ Режим CMD", "gui_save": "Сохранить пресет",
            "gui_graph_live": "ГРАФИК СКОРОСТИ И ПЛОТНОСТИ (60 FPS)", "gui_graph_prev": "ПРОФИЛЬ ПЛОТНОСТИ ТРЕКА И 4 ЛИНИИ",
        },
        "en": {
            "init": "INITIALIZING OTFC", "hw_diag": "SYSTEM & DISK DIAGNOSTICS",
            "anim_pool": "Anim pool", "stage": "Stage", "progress": "Progress", "disk": "DISK", "ram": "RAM", "dir": "FOLDER",
            "mode_hdr": "OPTIMIZATION MODE [1..8]", "params_hdr": "PROCESSING & RAM SETTINGS",
            "cols_hint": "2 columns • hotkeys in [ ]", "files_hdr": "CHART FILES (.JSON)",
            "selected": "Selected", "total_json": "Total JSON", "no_json": "No .json files found here.",
            "on": "ON", "off": "OFF", "on_bal": "ON (bal.)", "saved": "saved", "not_saved": "none",
            "p_anti": "Spam Anti-Crash", "p_fin": "Smart Finale 30%", "p_sus": "Sustains",
            "p_ign": "Ignore event(s)", "p_bak": "Backups (.bak)", "p_ram": "RAM Profile",
            "p_theme": "Theme", "p_lang": "Language", "o_input": "[O]", "notes_w": "notes", "notes_cap": "NOTES",
            "preset_1_s": "3.3M/FILE", "preset_1_n": "1. CAP 3,300,000 NOTES/FILE", "preset_1_d": "Protects sparse notes (>=12ms) 100%; trims dense spam down to 3.3M.",
            "preset_2_s": "GLOBAL [D]", "preset_2_n": "2. GLOBAL POOL ACROSS FILES [D]", "preset_2_d": "Splits note pool across >=10 MB files (<10 MB kept 100%) + overflow.",
            "preset_3_s": "0.5ms", "preset_3_n": "3. ULTRA SPAM (0.5 ms | ~8,000 NPS)", "preset_3_d": "For ultra-dense spam charts: cleans <0.5ms overlaps & spikes.",
            "preset_4_s": "1.2ms", "preset_4_n": "4. RENDER PRO (1.2 ms | ~3,300 NPS)", "preset_4_d": "Sweet spot for H-Slice+JS / video rendering without crashes.",
            "preset_5_s": "15ms", "preset_5_n": "5. PLAYABLE LITE (15.0 ms | ~260 NPS)", "preset_5_d": "Optimizes 35K–300K charts: removes unplayable jack spam.",
            "preset_6_s": "CUT -50%", "preset_6_n": "6. SMART -50% REDUCTION (Half Notes)", "preset_6_d": "Halves any chart safely while keeping rare notes >=12ms intact.",
            "preset_7_s": "CLEANUP", "preset_7_n": "7. JSON CLEANUP (0.0 ms | 100% notes)", "preset_7_d": "Keeps all notes; compacts JSON cleanly via fast JSON.",
            "preset_8_s": "CUSTOM [C]", "preset_8_n": "8. CUSTOM SETTINGS [C] / [M]", "preset_8_d": "Set exact note cap (35k / 3.5m), % cut, target NPS, or ms step.",
            "sus_0": "OFF (original)", "sus_1": "MICRO <50ms -> 0", "sus_2": "ALL HOLDS -> 0",
            "bar_actions": "[Enter] RUN [Space] Pick [A/X] All [D] Pool [V] Scan [I] Insp [F] Lang [Z] GUI Window [?] Help [Q] Quit",
            "tag_ok": "OK", "tag_warn": "WARNING", "tag_err": "ERROR", "tag_info": "STATUS",
            "ready_msg": "OTFC {v} ready! Engine: {je} • {mb} MB anim pool.",
            "preset_loaded": "Loaded folder preset ({f})",
            "bot_hdr": "OTFC BOT • LIVE CHAT", "cat_est": "~est", "cat_exact": "exact",
            "bot_typing": "bot is analyzing...", "bot_online": "online",
            "bot_hello": "Hey! OTFC Bot {v} ({je}). Parsing & saving 5–10x faster!",
            "bot_empty": "No .json charts found here yet. Drop your charts in this folder!",
            "bot_chill": "Chill chart (~{n:,} notes). Just JSON cleanup [7] or [6] -50% works great.",
            "bot_act": "Getting spicy at {n:,} notes! Try [5] 15ms or [6] -50% for smooth play.",
            "bot_nerv": "Whoa, {n:,} notes! Spam is getting dense. Rare notes >=12ms stay 100% safe!",
            "bot_heavy_1": "Whoa, that's a really heavy song... {n:,} notes!",
            "bot_heavy_2": "H-Slice+JS will sweat here. Preset [1] 3.3M or [4] 1.2ms + Anti-Crash [G] saves it!",
            "bot_end_1": "THIS IS THE END!! Over 17 million notes ({n:,})!!",
            "bot_end_2": "The engine will explode on load! Hit [1] 3.3M or [2] Global Pool now!",
            "bot_scan_1": "Turbo-scanning chart structure, separating sparse notes from spam...",
            "bot_phase_2": "Calibrating ms step & two-zone finale cap — calm sections stay untouched!",
            "bot_phase_3": "Writing binary compacted JSON at maximum speed...",
            "bot_win_1": "Done! Trimmed {cut:,} spam notes ({pct:.1f}%). Runs super smooth now!",
            "bot_win_2": "Original backed up in .bak (restore via [R]).", "bot_win_nobak": "Written directly (no .bak).",
            "bot_zero": "0 notes cut — limit is softer than file. Try [5], [6] -50%, [D] or [C]!",
            "bot_tip_1": "Tip: Try Snow White, Summer, Winter, Autumn, or Spring themes!",
            "bot_tip_2": "Supports Psych / H-Slice+JS, FNF V-Slice and Codename Engine!",
            "bot_tip_3": "Switch freely between smooth 60 FPS GUI Window and CMD TUI anytime!",
            "bot_lang": "Switched to English! Bot ready to assist.",
            "queue": "QUEUE", "elapsed": "Elapsed", "total_prog": "Total progress", "file": "FILE",
            "speed": "Speed", "ratio": "Saved", "notes_lbl": "Notes", "done": "COMPLETED",
            "summary_title": "OPTIMIZATION COMPLETE", "summary_card": "OTFC SUMMARY REPORT",
            "files_cnt": "Files", "size_lbl": "Size", "cut_lbl": "Notes cut", "details": "PER-FILE DETAILS",
            "back_hint": "[Enter / Space] Back to menu   [Q / Esc] Exit",
            "zero_notes": "⚠ No FNF notes found in file (sectionNotes / V-Slice / Codename).",
            "zero_cut": "ℹ 0 notes removed: preset is softer than chart. Try [5], [6] -50%, [D] or [C]!",
            "lang_sw": "Lang -> {l}", "any_key": "Press any key to return...",
            "gui_run": "▶ RUN OPTIMIZATION", "gui_all": "Select All", "gui_no_ev": "No Events",
            "gui_scan": "Scan Folder", "gui_insp": "Inspector", "gui_bak": ".bak Manager",
            "gui_cmd": ">_ CMD Mode", "gui_save": "Save Preset",
            "gui_graph_live": "LIVE SPEED & DENSITY GRAPH (60 FPS)", "gui_graph_prev": "TRACK DENSITY PROFILE & 4 LANES",
        },
        "es": {
            "init": "INICIANDO OTFC", "hw_diag": "DIAGNÓSTICO DE SISTEMA Y DISCO",
            "anim_pool": "Anim pool", "stage": "Paso", "progress": "Progreso", "disk": "DISCO", "ram": "RAM", "dir": "CARPETA",
            "mode_hdr": "MODO DE OPTIMIZACIÓN [1..8]", "params_hdr": "PARÁMETROS Y RAM",
            "cols_hint": "2 columnas • teclas en [ ]", "files_hdr": "ARCHIVOS DEL CHART (.JSON)",
            "selected": "Elegidos", "total_json": "Total JSON", "no_json": "No hay archivos .json aquí.",
            "on": "ON", "off": "OFF", "on_bal": "ON (bal.)", "saved": "guardado", "not_saved": "no",
            "p_anti": "Anti-Crash Spam", "p_fin": "Final Suave 30%", "p_sus": "Sustains",
            "p_ign": "Ignorar event(s)", "p_bak": "Copias (.bak)", "p_ram": "Perfil RAM",
            "p_theme": "Tema", "p_lang": "Idioma", "o_input": "[O]", "notes_w": "notas", "notes_cap": "NOTAS",
            "preset_1_s": "3.3M/ARCH", "preset_1_n": "1. LÍMITE 3,300,000 NOTAS/ARCHIVO", "preset_1_d": "Protege notas raras (>=12ms); recorta spam denso hasta 3.3M.",
            "preset_2_s": "GLOBAL [D]", "preset_2_n": "2. LÍMITE GLOBAL ENTRE ARCHIVOS [D]", "preset_2_d": "Divide el total entre archivos >=10 MB (menores <10 MB al 100%).",
            "preset_3_s": "0.5ms", "preset_3_n": "3. ULTRA SPAM (0.5 ms | ~8,000 NPS)", "preset_3_d": "Para charts ultra-spam: elimina duplicados <0.5ms.",
            "preset_4_s": "1.2ms", "preset_4_n": "4. RENDER PRO (1.2 ms | ~3,300 NPS)", "preset_4_d": "Estándar ideal para H-Slice+JS y render sin crashes.",
            "preset_5_s": "15ms", "preset_5_n": "5. JUGABLE LITE (15.0 ms | ~260 NPS)", "preset_5_d": "Optimiza charts de 35K–300K notas quitando spam injugable.",
            "preset_6_s": "CORTE -50%", "preset_6_n": "6. REDUCCIÓN INTELIGENTE -50%", "preset_6_d": "Reduce cualquier chart a la mitad protegiendo notas >=12ms.",
            "preset_7_s": "LIMPIEZA", "preset_7_n": "7. LIMPIEZA JSON (0.0 ms | 100% notas)", "preset_7_d": "Conserva todas las notas, compacta JSON.",
            "preset_8_s": "PROPIO [C]", "preset_8_n": "8. AJUSTE PERSONALIZADO [C] / [M]", "preset_8_d": "Define límite exacto (35k / 3.5m), %, NPS o paso en ms.",
            "sus_0": "OFF (original)", "sus_1": "MICRO <50ms -> 0", "sus_2": "TODAS COLAS -> 0",
            "bar_actions": "[Enter] INICIAR [Space] Elegir [A/X] Todos [D] Global [V] Scan [I] Insp [F] Idioma [Z] Ventana GUI [?] Ayuda [Q] Salir",
            "tag_ok": "OK", "tag_warn": "AVISO", "tag_err": "ERROR", "tag_info": "ESTADO",
            "ready_msg": "¡OTFC {v} listo! Motor: {je} • {mb} MB anim.",
            "preset_loaded": "Preset cargado de la carpeta ({f})",
            "bot_hdr": "BOT OTFC • CHAT EN VIVO", "cat_est": "~est", "cat_exact": "exacto",
            "bot_typing": "bot analizando...", "bot_online": "en línea",
            "bot_hello": "¡Hola! Bot OTFC {v} ({je}). ¡5–10x más rápido!",
            "bot_empty": "No hay archivos .json aquí. ¡Pon tus charts en esta carpeta!",
            "bot_chill": "Canción tranquila (~{n:,} notas). Con [7] Limpieza o [6] -50% basta.",
            "bot_act": "¡Esto toma ritmo ({n:,} notas)! Prueba [5] 15ms o [6] -50%.",
            "bot_nerv": "¡Uf, {n:,} notas! El spam se pone denso. Las notas >=12ms siguen al 100%.",
            "bot_heavy_1": "Uf, esta canción es muy pesada... ¡{n:,} notas!",
            "bot_heavy_2": "H-Slice+JS sufrirá aquí. ¡Usa [1] 3.3M o [4] 1.2ms + Anti-Crash [G]!",
            "bot_end_1": "¡¡¡ES EL FIN!!! ¡¡Más de 17 millones de notas ({n:,})!!",
            "bot_end_2": "¡El motor va a explotar! ¡Pulsa [1] 3.3M o [2] Pool Global ya!",
            "bot_scan_1": "Escaneando estructura a máxima velocidad, midiendo spam...",
            "bot_phase_2": "Calibrando milisegundos y balance del final — ¡zonas calmas protegidas!",
            "bot_phase_3": "Escribiendo JSON binario compacto sin spam...",
            "bot_win_1": "¡Listo! Cortadas {cut:,} notas de spam ({pct:.1f}%). ¡Ahora irá fluido!",
            "bot_win_2": "Copia original guardada en .bak (restaura con [R]).", "bot_win_nobak": "Guardado directo (sin .bak).",
            "bot_zero": "0 notas cortadas: el límite es mayor que el chart.",
            "bot_tip_1": "Tip: ¡Prueba los temas Blanco, Verano, Invierno, Otoño y Primavera!",
            "bot_tip_2": "¡Compatible con Psych / H-Slice+JS, FNF V-Slice y Codename Engine!",
            "bot_tip_3": "¡Cambia entre la Ventana GUI 60 FPS y el modo CMD cuando quieras!",
            "bot_lang": "¡Cambiado a Español! Bot listo.",
            "queue": "COLA", "elapsed": "Tiempo", "total_prog": "Progreso total", "file": "ARCHIVO",
            "speed": "Velocidad", "ratio": "Ahorro", "notes_lbl": "Notas", "done": "COMPLETADO",
            "summary_title": "OPTIMIZACIÓN COMPLETADA", "summary_card": "REPORTE FINAL OTFC",
            "files_cnt": "Archivos", "size_lbl": "Tamaño", "cut_lbl": "Notas cortadas", "details": "DETALLES POR ARCHIVO",
            "back_hint": "[Enter / Space] Volver   [Q / Esc] Salir",
            "zero_notes": "⚠ No se hallaron notas FNF.", "zero_cut": "ℹ 0 notas cortadas.",
            "lang_sw": "Idioma -> {l}", "any_key": "Pulsa cualquier tecla...",
            "gui_run": "▶ OPTIMIZAR AHORA", "gui_all": "Todos", "gui_no_ev": "Sin Events",
            "gui_scan": "Escanear", "gui_insp": "Inspector", "gui_bak": "Gestor .bak",
            "gui_cmd": ">_ Modo CMD", "gui_save": "Guardar Preset",
            "gui_graph_live": "GRÁFICO EN VIVO (60 FPS)", "gui_graph_prev": "PERFIL DE DENSIDAD Y 4 FLECHAS",
        },
        "pt": {
            "init": "INICIANDO OTFC", "hw_diag": "DIAGNÓSTICO DE SISTEMA E DISCO",
            "anim_pool": "Pool anim", "stage": "Etapa", "progress": "Progresso", "disk": "DISCO", "ram": "RAM", "dir": "PASTA",
            "mode_hdr": "MODO DE OTIMIZAÇÃO [1..8]", "params_hdr": "PARÂMETROS E RAM",
            "cols_hint": "2 colunas • teclas em [ ]", "files_hdr": "ARQUIVOS DO CHART (.JSON)",
            "selected": "Marcados", "total_json": "Total JSON", "no_json": "Nenhum arquivo .json encontrado.",
            "on": "ON", "off": "OFF", "on_bal": "ON (bal.)", "saved": "salvo", "not_saved": "não",
            "p_anti": "Anti-Crash Spam", "p_fin": "Final Suave 30%", "p_sus": "Sustains",
            "p_ign": "Ignorar event(s)", "p_bak": "Backups (.bak)", "p_ram": "Perfil RAM",
            "p_theme": "Tema", "p_lang": "Idioma", "o_input": "[O]", "notes_w": "notas", "notes_cap": "NOTAS",
            "preset_1_s": "3.3M/ARQ", "preset_1_n": "1. LIMITE 3.300.000 NOTAS/ARQUIVO", "preset_1_d": "Protege notas raras (>=12ms); corta spam denso até 3.3M.",
            "preset_2_s": "GLOBAL [D]", "preset_2_n": "2. LIMITE GLOBAL ENTRE ARQUIVOS [D]", "preset_2_d": "Divide o total nos arquivos >=10 MB (menores <10 MB ficam 100%).",
            "preset_3_s": "0.5ms", "preset_3_n": "3. ULTRA SPAM (0.5 ms | ~8.000 NPS)", "preset_3_d": "Para charts mega-spam: remove duplicatas <0.5ms.",
            "preset_4_s": "1.2ms", "preset_4_n": "4. RENDER PRO (1.2 ms | ~3.300 NPS)", "preset_4_d": "Padrão ouro para H-Slice+JS e render sem crashes.",
            "preset_5_s": "15ms", "preset_5_n": "5. JOGÁVEL LITE (15.0 ms | ~260 NPS)", "preset_5_d": "Otimiza charts de 35K–300K notas removendo spam impossível.",
            "preset_6_s": "CORTE -50%", "preset_6_n": "6. REDUÇÃO INTELIGENTE -50%", "preset_6_d": "Reduz qualquer chart pela metade protegendo notas >=12ms.",
            "preset_7_s": "LIMPEZA", "preset_7_n": "7. LIMPEZA JSON (0.0 ms | 100% notas)", "preset_7_d": "Mantém todas as notas, compacta JSON.",
            "preset_8_s": "PRÓPRIO [C]", "preset_8_n": "8. CONFIG. PERSONALIZADA [C] / [M]", "preset_8_d": "Defina limite exato (35k / 3.5m), %, NPS ou passo em ms.",
            "sus_0": "OFF (original)", "sus_1": "MICRO <50ms -> 0", "sus_2": "TODAS CALDAS -> 0",
            "bar_actions": "[Enter] RODAR [Space] Marcar [A/X] Todos [D] Global [V] Scan [I] Insp [F] Idioma [Z] Janela GUI [?] Ajuda [Q] Sair",
            "tag_ok": "OK", "tag_warn": "AVISO", "tag_err": "ERRO", "tag_info": "STATUS",
            "ready_msg": "OTFC {v} pronto! Motor: {je} • {mb} MB anim.",
            "preset_loaded": "Preset carregado da pasta ({f})",
            "bot_hdr": "BOT OTFC • CHAT AO VIVO", "cat_est": "~est", "cat_exact": "exato",
            "bot_typing": "bot analisando...", "bot_online": "online",
            "bot_hello": "E aí! Bot OTFC {v} ({je}). 5–10x mais rápido agora!",
            "bot_empty": "Nenhum .json aqui ainda. Coloque seus charts nesta pasta!",
            "bot_chill": "Música de boa (~{n:,} notas). Só limpeza JSON [7] ou [6] -50% já resolve.",
            "bot_act": "Ficando rápido ({n:,} notas)! Tente [5] 15ms ou [6] -50%.",
            "bot_nerv": "Eita, {n:,} notas! O spam tá ficando denso. Notas >=12ms ficam 100% salvas!",
            "bot_heavy_1": "Nossa, essa música é bem pesada... {n:,} notas!",
            "bot_heavy_2": "H-Slice+JS vai suar! Use [1] 3.3M ou [4] 1.2ms + Anti-Crash [G]!",
            "bot_end_1": "É O FIM!! Mais de 17 milhões de notas ({n:,})!!",
            "bot_end_2": "O jogo vai fechar na hora! Ative [1] 3.3M ou [2] Pool Global agora!",
            "bot_scan_1": "Lendo estrutura do chart no motor turbo, separando notas...",
            "bot_phase_2": "Calibrando ms e balanço do final — partes calmas ficam intactas!",
            "bot_phase_3": "Escrevendo JSON binário compacto em velocidade máxima...",
            "bot_win_1": "Pronto! Cortamos {cut:,} notas de spam ({pct:.1f}%). Agora vai rodar liso!",
            "bot_win_2": "Original salvo em .bak (restaure com [R]).", "bot_win_nobak": "Salvo direto (sem .bak).",
            "bot_zero": "0 notas cortadas: limite maior que o chart.",
            "bot_tip_1": "Dica: Experimente os temas Branco, Verão, Inverno, Outono e Primavera!",
            "bot_tip_2": "Suporta Psych / H-Slice+JS, FNF V-Slice e Codename Engine!",
            "bot_tip_3": "Alterne livremente entre a Janela GUI 60 FPS e o modo CMD!",
            "bot_lang": "Idioma alterado para Português! Bot pronto.",
            "queue": "FILA", "elapsed": "Tempo", "total_prog": "Progresso total", "file": "ARQUIVO",
            "speed": "Velocidade", "ratio": "Redução", "notes_lbl": "Notas", "done": "CONCLUÍDO",
            "summary_title": "OTIMIZAÇÃO CONCLUÍDA", "summary_card": "RELATÓRIO FINAL OTFC",
            "files_cnt": "Arquivos", "size_lbl": "Tamanho", "cut_lbl": "Notas cortadas", "details": "DETALHES POR ARQUIVO",
            "back_hint": "[Enter / Space] Voltar   [Q / Esc] Sair",
            "zero_notes": "⚠ Nenhuma nota FNF encontrada.", "zero_cut": "ℹ 0 notas removidas.",
            "lang_sw": "Idioma -> {l}", "any_key": "Pressione qualquer tecla...",
            "gui_run": "▶ RODAR OTIMIZAÇÃO", "gui_all": "Todos", "gui_no_ev": "Sem Events",
            "gui_scan": "Escanear", "gui_insp": "Inspetor", "gui_bak": "Gerir .bak",
            "gui_cmd": ">_ Modo CMD", "gui_save": "Salvar Preset",
            "gui_graph_live": "GRÁFICO AO VIVO (60 FPS)", "gui_graph_prev": "PERFIL DO CHART E 4 SETAS",
        },
        "id": {
            "init": "MEMULAI OTFC", "hw_diag": "DIAGNOSTIK SISTEM & DISK",
            "anim_pool": "Pool anim", "stage": "Tahap", "progress": "Progres", "disk": "DISK", "ram": "RAM", "dir": "FOLDER",
            "mode_hdr": "MODE OPTIMASI [1..8]", "params_hdr": "PENGATURAN & RAM",
            "cols_hint": "2 kolom • tombol pintas di [ ]", "files_hdr": "FILE CHART (.JSON)",
            "selected": "Dipilih", "total_json": "Total JSON", "no_json": "Tidak ada file .json di sini.",
            "on": "ON", "off": "OFF", "on_bal": "ON (bal.)", "saved": "tersimpan", "not_saved": "belum",
            "p_anti": "Anti-Crash Spam", "p_fin": "Akhir Halus 30%", "p_sus": "Sustain",
            "p_ign": "Abaikan event(s)", "p_bak": "Cadangan (.bak)", "p_ram": "Profil RAM",
            "p_theme": "Tema", "p_lang": "Bahasa", "o_input": "[O]", "notes_w": "not", "notes_cap": "NOT",
            "preset_1_s": "3.3M/FILE", "preset_1_n": "1. BATAS 3.300.000 NOT/FILE", "preset_1_d": "Melindungi not normal (>=12ms); potong spam padat hingga 3.3M.",
            "preset_2_s": "GLOBAL [D]", "preset_2_n": "2. BATAS TOTAL SEMUA FILE [D]", "preset_2_d": "Membagi total not ke file >=10 MB (file <10 MB utuh 100%).",
            "preset_3_s": "0.5ms", "preset_3_n": "3. ULTRA SPAM (0.5 ms | ~8.000 NPS)", "preset_3_d": "Untuk chart super-spam: hapus duplikat mikro <0.5ms.",
            "preset_4_s": "1.2ms", "preset_4_n": "4. RENDER PRO (1.2 ms | ~3.300 NPS)", "preset_4_d": "Standar emas H-Slice+JS & render video tanpa crash.",
            "preset_5_s": "15ms", "preset_5_n": "5. RINGAN MAIN (15.0 ms | ~260 NPS)", "preset_5_d": "Optimasi chart 35K–300K not: hapus jack spam tak playable.",
            "preset_6_s": "POTONG -50%", "preset_6_n": "6. POTONG PINTAR -50% (Setengah Not)", "preset_6_d": "Mengurangi not 50% sambil menjaga not normal >=12ms.",
            "preset_7_s": "BERSIHKAN", "preset_7_n": "7. BERSIHKAN JSON (0.0 ms | 100% not)", "preset_7_d": "Semua not aman, dipadatkan cepat.",
            "preset_8_s": "KUSTOM [C]", "preset_8_n": "8. PENGATURAN KUSTOM [C] / [M]", "preset_8_d": "Atur batas not (35k / 3.5m), % potong, NPS, atau langkah ms.",
            "sus_0": "OFF (asli)", "sus_1": "MIKRO <50ms -> 0", "sus_2": "SEMUA EKOR -> 0",
            "bar_actions": "[Enter] MULAI [Space] Pilih [A/X] Semua [D] Global [V] Scan [I] Insp [F] Bahasa [Z] Jendela GUI [?] Info [Q] Keluar",
            "tag_ok": "OK", "tag_warn": "AWAS", "tag_err": "ERROR", "tag_info": "STATUS",
            "ready_msg": "OTFC {v} siap! Mesin: {je} • {mb} MB animasi.",
            "preset_loaded": "Preset dimuat dari folder ({f})",
            "bot_hdr": "BOT OTFC • LIVE CHAT", "cat_est": "~est", "cat_exact": "pasti",
            "bot_typing": "bot menganalisa...", "bot_online": "online",
            "bot_hello": "Halo! Bot OTFC {v} ({je}). 5–10x lebih cepat!",
            "bot_empty": "Belum ada file .json di sini. Taruh chart kamu di folder ini!",
            "bot_chill": "Lagu santai (~{n:,} not). Cukup bersihkan JSON [7] atau potong [6] -50%.",
            "bot_act": "Mulai cepat ({n:,} not)! Coba [5] 15ms atau [6] -50% biar makin mulus.",
            "bot_nerv": "Waduh, {n:,} not! Spam mulai rapat. Not normal >=12ms tetap aman 100%!",
            "bot_heavy_1": "Wah, lagu ini berat banget... {n:,} not!",
            "bot_heavy_2": "H-Slice+JS bakal ngos-ngosan! Pakai [1] 3.3M atau [4] 1.2ms + Anti-Crash [G]!",
            "bot_end_1": "INI TAMAT!! Lebih dari 17 juta not ({n:,})!!",
            "bot_end_2": "Engine bakal langsung crash! Pakai [1] 3.3M atau [2] Pool Global sekarang!",
            "bot_scan_1": "Memindai struktur chart dengan mesin turbo, menghitung spam...",
            "bot_phase_2": "Kalibrasi batas ms & keseimbangan akhir — bagian santai tetap utuh!",
            "bot_phase_3": "Menulis JSON biner padat dengan kecepatan maksimal...",
            "bot_win_1": "Selesai! {cut:,} not spam dipotong ({pct:.1f}%). Dijamin lancar!",
            "bot_win_2": "File asli aman di .bak (pulihkan pakai [R]).", "bot_win_nobak": "Disimpan langsung (tanpa .bak).",
            "bot_zero": "0 not dipotong: batas lebih longgar dari chart.",
            "bot_tip_1": "Tips: Coba tema Putih Salju, Musim Panas, Dingin, Gugur & Semi!",
            "bot_tip_2": "Mendukung Psych / H-Slice+JS, FNF V-Slice dan Codename Engine!",
            "bot_tip_3": "Bisa ganti antara Jendela GUI 60 FPS dan mode CMD kapan saja!",
            "bot_lang": "Bahasa diganti ke Indonesia! Bot siap membantu.",
            "queue": "ANTREAN", "elapsed": "Waktu", "total_prog": "Progres total", "file": "FILE",
            "speed": "Kecepatan", "ratio": "Hemat", "notes_lbl": "Not", "done": "SELESAI",
            "summary_title": "OPTIMASI SELESAI", "summary_card": "LAPORAN AKHIR OTFC",
            "files_cnt": "File", "size_lbl": "Ukuran", "cut_lbl": "Not dipotong", "details": "RINCIAN PER FILE",
            "back_hint": "[Enter / Space] Kembali   [Q / Esc] Keluar",
            "zero_notes": "⚠ Tidak ditemukan not FNF.", "zero_cut": "ℹ 0 not dipotong.",
            "lang_sw": "Bahasa -> {l}", "any_key": "Tekan tombol apa saja...",
            "gui_run": "▶ MULAI OPTIMASI", "gui_all": "Semua", "gui_no_ev": "Tanpa Event",
            "gui_scan": "Scan Folder", "gui_insp": "Inspektor", "gui_bak": "Kelola .bak",
            "gui_cmd": ">_ Mode CMD", "gui_save": "Simpan Preset",
            "gui_graph_live": "GRAFIK KECEPATAN (60 FPS)", "gui_graph_prev": "PROFIL KEPADATAN & 4 PANAH",
        },
    }

    def tr(lang, key, **kw):
        txt = LANG_DATA.get(lang, LANG_DATA["ru"]).get(key) or LANG_DATA["ru"].get(key, key)
        return txt.format(**kw) if kw else txt

    # ---------- 9 ТЕМ: БЕЛАЯ, СЕЗОННЫЕ (ЛЕТО / ЗИМА / ОСЕНЬ / ВЕСНА) И НЕОНОВЫЕ ----------
    THEMES = [
        {
            "name": "SNOW WHITE (Белая)",
            "primary": "\033[38;2;120;195;255m", "secondary": "\033[38;2;220;235;255m",
            "accent": "\033[38;2;140;160;255m", "border": "\033[38;2;160;190;230m",
            "card": "\033[38;2;130;155;190m", "bg_row": "\033[48;2;45;65;95m",
            "bg_pill": "\033[48;2;30;110;210m\033[38;2;255;255;255m\033[1m",
            "grad": ("\033[38;2;245;250;255m", "\033[38;2;215;235;255m", "\033[38;2;185;218;255m",
                     "\033[38;2;155;200;255m", "\033[38;2;130;185;250m", "\033[38;2;105;170;245m"),
            "hex": {"bg": "#F2F5FA", "card": "#FFFFFF", "card2": "#E3EAF4", "pri": "#0066CC", "sec": "#6D28D9",
                    "acc": "#0284C7", "grn": "#0E9F6E", "ylw": "#C27803", "red": "#DC2626", "txt": "#111827", "mut": "#5B687A", "brd": "#C2CFE0", "btn_fg": "#FFFFFF"},
        },
        {
            "name": "SUMMER BREEZE (Лето)",
            "primary": "\033[38;2;56;215;255m", "secondary": "\033[38;2;46;240;165m",
            "accent": "\033[38;2;115;235;255m", "border": "\033[38;2;45;200;175m",
            "card": "\033[38;2;45;140;135m", "bg_row": "\033[48;2;18;75;72m",
            "bg_pill": "\033[48;2;14;155;125m\033[38;2;255;255;255m\033[1m",
            "grad": ("\033[38;2;46;245;155m", "\033[38;2;50;235;185m", "\033[38;2;55;225;215m",
                     "\033[38;2;65;215;245m", "\033[38;2;90;205;255m", "\033[38;2;125;225;255m"),
            "hex": {"bg": "#EAFBF5", "card": "#FFFFFF", "card2": "#D3F4EC", "pri": "#0099CC", "sec": "#10B981",
                    "acc": "#0EA5E9", "grn": "#059669", "ylw": "#D97706", "red": "#E11D48", "txt": "#0B3B36", "mut": "#407A72", "brd": "#7DD4C4", "btn_fg": "#FFFFFF"},
        },
        {
            "name": "WINTER FROST (Зима)",
            "primary": "\033[38;2;125;225;255m", "secondary": "\033[38;2;195;240;255m",
            "accent": "\033[38;2;80;175;255m", "border": "\033[38;2;95;175;225m",
            "card": "\033[38;2;75;120;165m", "bg_row": "\033[48;2;28;62;98m",
            "bg_pill": "\033[48;2;45;145;215m\033[38;2;255;255;255m\033[1m",
            "grad": ("\033[38;2;220;248;255m", "\033[38;2;180;235;255m", "\033[38;2;135;218;255m",
                     "\033[38;2;95;195;255m", "\033[38;2;70;168;255m", "\033[38;2;55;140;235m"),
            "hex": {"bg": "#EDF5FF", "card": "#FFFFFF", "card2": "#DCEBFF", "pri": "#1D6FE8", "sec": "#0EA5E9",
                    "acc": "#4F46E5", "grn": "#0D9488", "ylw": "#B45309", "red": "#E11D48", "txt": "#0F2442", "mut": "#537299", "brd": "#9CC2F0", "btn_fg": "#FFFFFF"},
        },
        {
            "name": "AUTUMN HARVEST (Осень)",
            "primary": "\033[38;2;255;165;60m", "secondary": "\033[38;2;255;95;75m",
            "accent": "\033[38;2;255;205;75m", "border": "\033[38;2;215;125;55m",
            "card": "\033[38;2;155;90;50m", "bg_row": "\033[48;2;86;44;24m",
            "bg_pill": "\033[48;2;195;88;28m\033[38;2;255;255;255m\033[1m",
            "grad": ("\033[38;2;255;220;100m", "\033[38;2;255;185;75m", "\033[38;2;255;145;60m",
                     "\033[38;2;245;105;55m", "\033[38;2;225;70;55m", "\033[38;2;195;50;55m"),
            "hex": {"bg": "#FDF5EC", "card": "#FFFBF6", "card2": "#F5E2CE", "pri": "#C2590A", "sec": "#B91C1C",
                    "acc": "#D97706", "grn": "#3F7D20", "ylw": "#B45309", "red": "#B91C1C", "txt": "#3B200C", "mut": "#8C6244", "brd": "#DFB38A", "btn_fg": "#FFFFFF"},
        },
        {
            "name": "SPRING BLOSSOM (Весна)",
            "primary": "\033[38;2;255;155;205m", "secondary": "\033[38;2;115;240;185m",
            "accent": "\033[38;2;195;150;255m", "border": "\033[38;2;225;125;175m",
            "card": "\033[38;2;155;85;125m", "bg_row": "\033[48;2;86;36;66m",
            "bg_pill": "\033[48;2;215;65;135m\033[38;2;255;255;255m\033[1m",
            "grad": ("\033[38;2;255;185;220m", "\033[38;2;255;150;200m", "\033[38;2;235;145;235m",
                     "\033[38;2;185;175;255m", "\033[38;2;135;225;220m", "\033[38;2;110;240;185m"),
            "hex": {"bg": "#FFF2F7", "card": "#FFFFFF", "card2": "#FCE0EC", "pri": "#DB2777", "sec": "#059669",
                    "acc": "#7C3AED", "grn": "#059669", "ylw": "#D97706", "red": "#E11D48", "txt": "#3B1227", "mut": "#8C5A74", "brd": "#EEADC8", "btn_fg": "#FFFFFF"},
        },
        {
            "name": "CYBER NEON",
            "primary": "\033[38;2;0;242;255m", "secondary": "\033[38;2;255;70;195m",
            "accent": "\033[38;2;145;105;255m", "border": "\033[38;2;38;180;222m",
            "card": "\033[38;2;64;110;155m", "bg_row": "\033[48;2;22;58;92m",
            "bg_pill": "\033[48;2;190;42;140m\033[38;2;255;255;255m\033[1m",
            "grad": ("\033[38;2;0;245;255m", "\033[38;2;40;208;255m", "\033[38;2;88;168;255m",
                     "\033[38;2;142;122;255m", "\033[38;2;205;88;235m", "\033[38;2;255;68;190m"),
            "hex": {"bg": "#080D16", "card": "#0F1726", "card2": "#162238", "pri": "#00F2FF", "sec": "#FF46C3",
                    "acc": "#9169FF", "grn": "#2EE59D", "ylw": "#FFC41C", "red": "#FF485C", "txt": "#F0F6FF", "mut": "#7D8CA8", "brd": "#214968", "btn_fg": "#080D16"},
        },
        {
            "name": "CRIMSON OVERDRIVE",
            "primary": "\033[38;2;255;82;95m", "secondary": "\033[38;2;255;185;45m",
            "accent": "\033[38;2;255;60;140m", "border": "\033[38;2;215;58;78m",
            "card": "\033[38;2;150;58;72m", "bg_row": "\033[48;2;82;26;38m",
            "bg_pill": "\033[48;2;210;42;62m\033[38;2;255;255;255m\033[1m",
            "grad": ("\033[38;2;255;60;80m", "\033[38;2;255;95;75m", "\033[38;2;255;130;60m",
                     "\033[38;2;255;165;50m", "\033[38;2;255;195;45m", "\033[38;2;255;225;80m"),
            "hex": {"bg": "#11070B", "card": "#1D0B12", "card2": "#2C111B", "pri": "#FF525F", "sec": "#FFB92D",
                    "acc": "#FF3C8C", "grn": "#2EE59D", "ylw": "#FFC41C", "red": "#FF334B", "txt": "#FFF2F4", "mut": "#A67C87", "brd": "#632231", "btn_fg": "#11070B"},
        },
        {
            "name": "MATRIX EMERALD",
            "primary": "\033[38;2;46;245;155m", "secondary": "\033[38;2;0;220;180m",
            "accent": "\033[38;2;165;255;75m", "border": "\033[38;2;32;185;115m",
            "card": "\033[38;2;40;125;88m", "bg_row": "\033[48;2;18;72;48m",
            "bg_pill": "\033[48;2;22;155;95m\033[38;2;255;255;255m\033[1m",
            "grad": ("\033[38;2;175;255;110m", "\033[38;2;115;250;130m", "\033[38;2;55;245;150m",
                     "\033[38;2;25;230;165m", "\033[38;2;15;205;175m", "\033[38;2;10;180;165m"),
            "hex": {"bg": "#06100A", "card": "#0B1D13", "card2": "#122E1E", "pri": "#2EF59B", "sec": "#00DCB4",
                    "acc": "#A5FF4B", "grn": "#2EF59B", "ylw": "#FFE04B", "red": "#FF5C6C", "txt": "#EDFFF5", "mut": "#6EA388", "brd": "#1D5E3C", "btn_fg": "#06100A"},
        },
        {
            "name": "SYNTHWAVE SUNSET",
            "primary": "\033[38;2;255;110;199m", "secondary": "\033[38;2;255;180;70m",
            "accent": "\033[38;2;168;95;255m", "border": "\033[38;2;210;85;175m",
            "card": "\033[38;2;135;75;145m", "bg_row": "\033[48;2;72;28;86m",
            "bg_pill": "\033[48;2;225;82;145m\033[38;2;255;255;255m\033[1m",
            "grad": ("\033[38;2;255;210;75m", "\033[38;2;255;165;95m", "\033[38;2;255;120;135m",
                     "\033[38;2;245;85;175m", "\033[38;2;195;80;235m", "\033[38;2;140;95;255m"),
            "hex": {"bg": "#100818", "card": "#1B0E2A", "card2": "#2A1640", "pri": "#FF6EC7", "sec": "#FFB446",
                    "acc": "#A85FFF", "grn": "#39F0A8", "ylw": "#FFD04B", "red": "#FF4E78", "txt": "#FDF2FF", "mut": "#9D82B5", "brd": "#5D2B78", "btn_fg": "#100818"},
        },
    ]

    class UI:
        CYAN = "\033[38;2;0;242;255m"
        BLUE = "\033[38;2;75;145;255m"
        VIOLET = "\033[38;2;150;105;255m"
        MAGENTA = "\033[38;2;255;70;195m"
        GREEN = "\033[38;2;46;229;157m"
        YELLOW = "\033[38;2;255;196;28m"
        RED = "\033[38;2;255;72;92m"
        WHITE = "\033[38;2;240;246;255m"
        SLATE = "\033[38;2;125;140;168m"
        BORDER = "\033[38;2;38;180;222m"
        CARD = "\033[38;2;64;110;155m"
        GRID = "\033[38;2;58;74;102m"
        BOLD = "\033[1m"
        DIM = "\033[2m"
        BG_ROW = "\033[48;2;22;58;92m"
        BG_PILL_ACT = "\033[48;2;190;42;140m\033[38;2;255;255;255m\033[1m"
        BG_CAP = "\033[48;2;0;132;168m\033[38;2;255;255;255m\033[1m"
        BG_ERR = "\033[48;2;165;28;48m\033[38;2;255;245;245m\033[1m"
        BG_WARN = "\033[48;2;170;95;15m\033[38;2;255;250;240m\033[1m"
        BG_OK = "\033[48;2;22;115;78m\033[38;2;240;255;245m\033[1m"
        RESET = "\033[0m"

    LOGO_GRAD = list(THEMES[5]["grad"])

    def apply_theme(t_idx):
        th = THEMES[t_idx % len(THEMES)]
        UI.CYAN, UI.MAGENTA, UI.VIOLET = th["primary"], th["secondary"], th["accent"]
        UI.BORDER, UI.CARD, UI.BG_ROW, UI.BG_PILL_ACT = th["border"], th["card"], th["bg_row"], th["bg_pill"]
        LOGO_GRAD[:] = th["grad"]

    LOGO_RAW = (
        " ██████╗   ████████╗  ███████╗   ██████╗",
        "██╔═══██╗  ╚══██╔══╝  ██╔════╝  ██╔════╝",
        "██║   ██║     ██║     █████╗    ██║     ",
        "██║   ██║     ██║     ██╔══╝    ██║     ",
        "╚██████╔╝     ██║     ██║       ╚██████╗",
        " ╚═════╝      ╚═╝     ╚═╝        ╚═════╝",
    )

    PRESETS = [
        {"id": 1, "ms": None, "target_notes": 3_300_000, "target_pct": None, "global_pool": False, "badge": "EXACT CAP"},
        {"id": 2, "ms": None, "target_notes": None, "target_pct": None, "global_pool": True, "badge": "SMART POOL"},
        {"id": 3, "ms": 0.5, "target_notes": None, "target_pct": None, "global_pool": False, "badge": "HIGH DENSITY"},
        {"id": 4, "ms": 1.2, "target_notes": None, "target_pct": None, "global_pool": False, "badge": "RENDER PRO"},
        {"id": 5, "ms": 15.0, "target_notes": None, "target_pct": None, "global_pool": False, "badge": "PLAYABLE"},
        {"id": 6, "ms": None, "target_notes": None, "target_pct": 50.0, "global_pool": False, "badge": "SMART -50%"},
        {"id": 7, "ms": 0.0, "target_notes": None, "target_pct": None, "global_pool": False, "badge": "LOSSLESS"},
        {"id": 8, "ms": 1.2, "target_notes": None, "target_pct": None, "global_pool": False, "badge": "CUSTOM", "custom": True},
    ]

    RAM_PROFILES = [
        {"name": "TURBO 700 МБ", "mb": 700}, {"name": "ULTRA 1024 МБ", "mb": 1024},
        {"name": "EXTREME 1536 МБ", "mb": 1536}, {"name": "MEDIUM 450 МБ", "mb": 450},
        {"name": "SAFE 256 МБ", "mb": 256}, {"name": "CUSTOM", "mb": 700, "custom": True},
    ]

    custom_cfg = {"mode": "target_notes", "value": 35_000, "configured": False}
    global_cfg = {"target_notes": 15_000_000, "strategy": "waterfill", "configured": False}
    ram_custom_mb = [700]
    last_term = [0, 0]
    quick_notes_cache = {}
    quick_curve_cache = {}

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    # ---------- ДВИЖОК АНИМАЦИЙ (100 МБ ПУЛ ОЗУ + ФОНОВЫЙ ПОТОК) ----------

    class AnimationEngine:
        def __init__(self, target_mb=ANIM_TARGET_MB):
            self.render_lock = threading.RLock()
            self._state_lock = threading.Lock()
            self._stop_evt = threading.Event()
            self._active = False
            self._draw_fn = None
            self._payload = {}
            self._tick = 0
            self._pool = None
            self.alloc_mb = 0
            for try_mb in (target_mb, 64, 32, 0):
                if try_mb <= 0: break
                try:
                    buf = bytearray(try_mb * 1024 * 1024)
                    for off in range(0, len(buf), 4096):
                        buf[off] = 1
                    self._pool = buf
                    self.alloc_mb = try_mb
                    break
                except MemoryError:
                    self._pool = None
            self._thread = threading.Thread(target=self._run, name="OTFC_AnimEngine", daemon=True)
            self._thread.start()

        def _run(self):
            while not self._stop_evt.is_set():
                draw_fn = payload = None
                tick = 0
                with self._state_lock:
                    if self._active and self._draw_fn is not None:
                        draw_fn = self._draw_fn; payload = dict(self._payload); self._tick += 1; tick = self._tick
                if draw_fn is not None:
                    try:
                        with self.render_lock: draw_fn(payload, tick)
                    except Exception: pass
                time.sleep(0.085)

        def start(self, draw_fn, force_clear=True, **init_payload):
            with self._state_lock:
                self._draw_fn = draw_fn; self._payload = dict(init_payload); self._tick = 0; self._active = True
                snap = dict(self._payload)
            with self.render_lock:
                if force_clear: last_term[0] = 0
                draw_fn(snap, 0)

        def update(self, **kwargs):
            with self._state_lock: self._payload.update(kwargs)

        def stop(self):
            with self._state_lock: self._active = False; self._draw_fn = None
            with self.render_lock: pass

        def shutdown(self):
            self.stop(); self._stop_evt.set(); self._pool = None

    anim = AnimationEngine(ANIM_TARGET_MB)

    # ---------- БОТ-КОМПАНЬОН ----------

    class BotCompanion:
        def __init__(self):
            self._lock = threading.Lock()
            self._msgs = []
            self._last_mood_tag = ""
            self._last_tip_at = time.perf_counter()
            self._tip_idx = 0

        def push(self, text, kind="info"):
            ts = datetime.now().strftime("%H:%M:%S")
            with self._lock:
                if self._msgs and self._msgs[-1][2] == text: return
                self._msgs.append((ts, kind, text))
                if len(self._msgs) > 30: del self._msgs[:-30]

        def snapshot(self):
            with self._lock: return list(self._msgs)

        def react_notes(self, note_count, has_file, lang, ctx_key="", force=False):
            if not has_file:
                if self._last_mood_tag != "empty" or force:
                    self._last_mood_tag = "empty"; self.push(tr(lang, "bot_empty"), "slate")
                return
            mood = "end" if note_count > 17_000_000 else ("heavy" if note_count >= 2_000_000 else ("nervous" if note_count >= 600_000 else ("active" if note_count >= 100_000 else "chill")))
            tag = f"{ctx_key}:{mood}"
            if tag == self._last_mood_tag and not force: return
            self._last_mood_tag = tag
            if mood == "end": self.push(tr(lang, "bot_end_1", n=note_count), "red"); self.push(tr(lang, "bot_end_2"), "yellow")
            elif mood == "heavy": self.push(tr(lang, "bot_heavy_1", n=note_count), "magenta"); self.push(tr(lang, "bot_heavy_2"), "cyan")
            elif mood == "nervous": self.push(tr(lang, "bot_nerv", n=note_count), "yellow")
            elif mood == "active": self.push(tr(lang, "bot_act", n=note_count), "cyan")
            else: self.push(tr(lang, "bot_chill", n=note_count), "green")

        def maybe_idle_tip(self, lang):
            now = time.perf_counter()
            if now - self._last_tip_at >= 14.0:
                self._last_tip_at = now; self._tip_idx = (self._tip_idx % 3) + 1
                self.push(tr(lang, f"bot_tip_{self._tip_idx}"), "slate")

    bot = BotCompanion()

    def _wrap_text(txt, max_w):
        if max_w <= 4 or len(txt) <= max_w: return [txt]
        out, cur = [], ""
        for word in txt.split(" "):
            if not cur: cur = word
            elif len(cur) + 1 + len(word) <= max_w: cur += " " + word
            else: out.append(cur); cur = word
            while len(cur) > max_w: out.append(cur[:max_w]); cur = cur[max_w:]
        if cur: out.append(cur)
        return out

    # ---------- ПРЕСЕТ ПАПКИ ----------

    def save_folder_preset(state):
        payload = {
            "otfc_preset_version": 9, "otfc_release": VERSION_TAG,
            "ui_mode": state["ui_mode"], "lang": state["lang"], "p_idx": state["p_idx"],
            "custom_cfg": dict(custom_cfg), "global_cfg": dict(global_cfg),
            "d_idx": state["d_idx"], "ram_custom_mb": int(ram_custom_mb[0]),
            "bak": bool(state["bak"]), "ignore_event": bool(state["ignore_event"]),
            "protect_finale": bool(state["protect_finale"]), "adaptive_spam": bool(state["adaptive_spam"]),
            "sus_mode": int(state["sus_mode"]), "theme_idx": int(state["theme_idx"]),
            "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        tmp_p = PRESET_FILENAME + ".tmp"
        with open(tmp_p, "wb") as f:
            f.write(_jdumps_bytes(payload, pretty=True))
        safe_replace(tmp_p, PRESET_FILENAME)

    def load_folder_preset(state):
        if not os.path.isfile(PRESET_FILENAME): return False, ""
        try:
            with open(PRESET_FILENAME, "rb") as f:
                data = _jloads(f.read())
            if not isinstance(data, dict): return False, "corrupt"
            if data.get("ui_mode") in ("gui", "cmd"):
                state["ui_mode"] = data["ui_mode"] if (data["ui_mode"] == "cmd" or TK_OK) else "cmd"
            if data.get("lang") in LANG_ORDER: state["lang"] = data["lang"]
            p_i = int(data.get("p_idx", state["p_idx"]))
            if 0 <= p_i < len(PRESETS): state["p_idx"] = p_i
            cc = data.get("custom_cfg")
            if isinstance(cc, dict) and cc.get("mode") in ("target_notes", "target_pct", "nps", "ms"):
                val = float(cc.get("value", 35_000))
                if val > 0:
                    custom_cfg.update({"mode": cc["mode"], "value": int(round(val)) if cc["mode"] == "target_notes" else val, "configured": bool(cc.get("configured", False))})
            gc = data.get("global_cfg")
            if isinstance(gc, dict):
                gv = int(gc.get("target_notes", 15_000_000))
                if gv >= 100: global_cfg["target_notes"] = gv
                if gc.get("strategy") in ("waterfill", "weighted"): global_cfg["strategy"] = gc["strategy"]
                global_cfg["configured"] = bool(gc.get("configured", False))
            d_i = int(data.get("d_idx", state["d_idx"]))
            if 0 <= d_i < len(RAM_PROFILES): state["d_idx"] = d_i
            rc_mb = int(data.get("ram_custom_mb", 700))
            if rc_mb >= 96: ram_custom_mb[0] = rc_mb
            for k in ("bak", "ignore_event", "protect_finale", "adaptive_spam"):
                if k in data: state[k] = bool(data[k])
            s_m = int(data.get("sus_mode", state["sus_mode"]))
            if 0 <= s_m <= 2: state["sus_mode"] = s_m
            state["theme_idx"] = int(data.get("theme_idx", state["theme_idx"])) % len(THEMES)
            apply_theme(state["theme_idx"])
            return True, ""
        except Exception as exc:
            return False, str(exc)

    # ---------- ОЗУ, РИСКИ, БАЛАНС ФИНАЛА ----------

    def get_ram_budget_params(ram_mb):
        ram_mb = max(96, int(ram_mb))
        ram_bytes = ram_mb * 1024 * 1024
        return {
            "ram_mb": ram_mb,
            "io_buf": min(96 * 1024 * 1024, max(8 * 1024 * 1024, ram_bytes // 10)),
            "chunk_chars": min(16 * 1024 * 1024, max(4 * 1024 * 1024, ram_bytes // 32)),
            "cache_limit": max(0, int(ram_bytes * 0.55) - 64 * 1024 * 1024),
        }

    def get_active_ram_mb(d_idx):
        prof = RAM_PROFILES[d_idx]
        return ram_custom_mb[0] if prof.get("custom") else prof["mb"]

    def get_active_ram_label(d_idx):
        prof = RAM_PROFILES[d_idx]
        return f"CUSTOM ({ram_custom_mb[0]} MB)" if prof.get("custom") else prof["name"]

    def get_ram_stats():
        try:
            stat = MEMORYSTATUSEX(); stat.dwLength = ctypes.sizeof(stat)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)): return 0.0, 0.0, 0
            return stat.ullTotalPhys / (1024 ** 3), stat.ullAvailPhys / (1024 ** 3), int(stat.dwMemoryLoad)
        except Exception: return 0.0, 0.0, 0

    def evaluate_ram_risk(ram_mb, pc):
        tot_ram, av_ram, load = get_ram_stats()
        if tot_ram <= 0: tot_ram, av_ram, load = pc["tot_ram"], pc["av_ram"], pc["load"]
        if tot_ram <= 0: return None
        ram_gb = (ram_mb + anim.alloc_mb) / 1024.0
        tot_label = "8 GB" if 7.2 <= tot_ram <= 8.5 else f"{tot_ram:.1f} GB"
        if tot_ram <= 8.5 and ram_mb >= 600:
            return {
                "level": "CRITICAL", "title": f"WARNING! ONLY {tot_label} RAM DETECTED!",
                "short": f"⚠ HIGH RAM RISK ({tot_label}, {load}% used): {ram_mb}MB (+{anim.alloc_mb}MB anim) may freeze PC!",
                "lines": [
                    f"System has {tot_label} ({tot_ram:.1f} GB) RAM and {load}% is in use ({av_ram:.1f} GB free).",
                    f"Allocating {ram_mb} MB + {anim.alloc_mb} MB animation pool is NOT recommended on 8 GB systems!",
                    "Severe stuttering, freeze or sudden shutdown may occur. Lower RAM limit via [H] / [O].",
                ],
            }
        if (av_ram > 0 and ram_gb >= av_ram * 0.50) or (load >= 78 and ram_mb >= 600):
            return {
                "level": "HIGH", "title": f"LOW FREE RAM! SYSTEM AT {load}% LOAD!",
                "short": f"⚠ FREE RAM LOW: {load}% used ({av_ram:.1f}/{tot_ram:.1f} GB free), {ram_mb}MB may stutter!",
                "lines": [f"Total RAM: {tot_ram:.1f} GB, already {load}% used ({av_ram:.1f} GB free).", f"{ram_mb} MB buffer creates heavy memory pressure."],
            }
        return None

    def calc_effective_ms(base_ms, is_fin, in_hard_burst, protect_finale, adaptive_spam):
        if base_ms <= 0.0: return 0.0
        eff = base_ms / 1.45 if (protect_finale and is_fin) else base_ms
        if adaptive_spam and in_hard_burst:
            eff = eff * 1.6 if (eff * 1.6) >= 0.6 else 0.6
        return eff

    def note_passes_ms(tm, prev_col_tm, sus, eff_ms):
        if eff_ms <= 0.0 or prev_col_tm == _NEG_INF: return True
        dt = abs(tm - prev_col_tm)
        return dt >= (eff_ms if eff_ms < 5.0 else 5.0) if sus >= 150.0 else dt >= eff_ms

    def resolve_sustain(sus, sus_mode):
        return 0.0 if (sus_mode == 2 or (sus_mode == 1 and sus < 50.0)) else sus

    def _parse_sus_field(raw_s):
        s = raw_s.strip()
        return 0.0 if (not s or s.lower() in ("null", "none", "false")) else float(s)

    def _parse_col_field(raw_c):
        try: return int(raw_c)
        except ValueError: return int(float(raw_c))

    def _check_out_of_order_bin(col_bins, col, tm, eff_ms):
        if eff_ms <= 0.0: return True
        b = int(tm // (eff_ms if eff_ms >= 0.05 else 0.05))
        s = col_bins.get(col)
        if s is None: s = set(); col_bins[col] = s
        if b in s: return False
        if len(s) >= 200_000: s.clear()
        s.add(b)
        return True

    def compute_two_zone_trimmers(total_orig, fin_orig, sp_body, dn_body, sp_fin, dn_fin, target_cap, protect_finale):
        k_body, k_fin = sp_body + dn_body, sp_fin + dn_fin
        k_all = k_body + k_fin

        def _mk_trim(sp_z, dn_z, tgt_z):
            k_z = sp_z + dn_z
            if tgt_z >= k_z: return ("none", 0, 1)
            if sp_z <= tgt_z and dn_z > 0: return ("dense_only", max(0, tgt_z - sp_z), dn_z)
            return ("all", max(0, tgt_z), max(1, k_z))

        if k_all <= target_cap: return ("none", 0, 1), ("none", 0, 1)
        if not protect_finale or k_body == 0 or k_fin == 0:
            k_sparse, k_dense = sp_body + sp_fin, dn_body + dn_fin
            tr = ("dense_only", target_cap - k_sparse, k_dense) if (k_sparse <= target_cap and k_dense > 0) else ("all", target_cap, max(1, k_all))
            return tr, tr

        nat_fin_share = fin_orig / max(1, total_orig)
        allowed_fin_share = min(0.45, max(0.30, nat_fin_share * 1.20))
        fin_cap = max(min(sp_fin, int(target_cap * 0.50)), int(target_cap * allowed_fin_share))
        fin_tgt = min(k_fin, fin_cap)
        body_tgt = target_cap - fin_tgt
        if body_tgt > k_body:
            body_tgt = k_body; fin_tgt = min(k_fin, target_cap - body_tgt)
        elif body_tgt < sp_body:
            body_tgt = int(round(target_cap * (k_body / k_all))); fin_tgt = max(0, target_cap - body_tgt)
        return _mk_trim(sp_body, dn_body, body_tgt), _mk_trim(sp_fin, dn_fin, fin_tgt)

    # ---------- УТИЛИТЫ И ORJSON/METEORJSON ПАРСИНГ СРЕЗОВ ----------

    def fmt_size(b):
        if b >= 1024 ** 3: return f"{b / (1024 ** 3):.2f} GB"
        if b >= 1024 ** 2: return f"{b / (1024 ** 2):.2f} MB"
        return f"{b / 1024:.1f} KB"

    def fmt_time(sec):
        sec = max(0.0, sec)
        if sec < 60: return f"{sec:.1f}s"
        if sec < 3600: return f"{int(sec // 60):02d}:{int(sec % 60):02d}"
        return f"{int(sec // 3600):02d}:{int((sec % 3600) // 60):02d}:{int(sec % 60):02d}"

    def is_event_file(fn):
        return os.path.basename(fn).lower() in ("event.json", "events.json")

    def parse_user_number(raw, allow_suffix=True, default_unit_g=False):
        s = raw.strip().lower().replace(" ", "").replace("_", "").replace("%", "")
        if not s: raise ValueError("empty")
        mult = 1.0
        if allow_suffix:
            if s.endswith(("k", "к")): mult, s = 1_000.0, s[:-1]
            elif s.endswith(("m", "м")): mult, s = 1_000_000.0, s[:-1]
            elif default_unit_g and s.endswith(("g", "г", "гб", "gb")):
                s = re.sub(r"(gb|гб|g|г)$", "", s); mult = 1024.0
        s = s.replace(",", "") if (s.count(",") > 1 and "." not in s) else s.replace(",", ".")
        val = float(s) * mult
        if val <= 0: raise ValueError("non-positive")
        return val

    def flush_keys():
        try:
            if msvcrt is not None:
                while msvcrt.kbhit(): msvcrt.getwch()
        except Exception: pass

    def copy_with_progress(src_fn, dst_fn, buf_sz, cb):
        tot, copied = os.path.getsize(src_fn), 0
        blk = min(16 * 1024 * 1024, max(4 * 1024 * 1024, buf_sz))
        with open(src_fn, "rb", buffering=blk) as fin, open(dst_fn, "wb", buffering=blk) as fout:
            while True:
                chunk = fin.read(blk)
                if not chunk: break
                fout.write(chunk); copied += len(chunk); cb((copied / max(1, tot)) * 100.0, copied)
        shutil.copystat(src_fn, dst_fn)

    def get_reg_val(path, name):
        if winreg is None: return None
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k: return winreg.QueryValueEx(k, name)[0]
        except Exception: return None

    def get_reg_str(path, name):
        v = get_reg_val(path, name)
        return str(v).strip("\x00 \t\r\n") if v is not None else ""

    def _parse_reg_vram_bytes(val):
        if isinstance(val, int): return max(0, val)
        if isinstance(val, (bytes, bytearray)) and len(val) in (4, 8): return int.from_bytes(val, "little", signed=False)
        return 0

    def get_wmic_info(cmd):
        try:
            cf = 0x08000000 if os.name == "nt" else 0
            raw = subprocess.check_output(cmd, shell=True, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.5, creationflags=cf).decode("utf-8", "ignore")
            lines = [l.strip() for l in raw.splitlines() if l.strip()]
            return lines[1] if len(lines) >= 2 else ""
        except Exception: return ""

    def detect_cpu():
        cpu = get_reg_str(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
        if not cpu: cpu = get_wmic_info("wmic cpu get name")
        return " ".join(cpu.split()) if cpu else "Unknown CPU"

    def _score_gpu(name, vram_bytes=0):
        low = name.lower()
        if any(x in low for x in ("basic display", "basic render", "virtual", "remote", "parsec", "idd", "spacedesk", "citrix", "vnc")): return -10_000
        score = 0
        discrete_kw = ("rx ", "radeon rx", "radeon pro", "rtx", "gtx", "geforce", "quadro", "titan", "arc a", "arc b", "5500", "5600", "5700", "6500", "6600", "6700", "6800", "6900", "7600", "7700", "7800", "7900", "9060", "9070", "vega ", "r9 ", "r7 ")
        if any(k in low for k in discrete_kw): score += 2500
        elif any(k in low for k in ("nvidia", "amd", "radeon")): score += 600
        if any(k in low for k in ("hd graphics", "uhd graphics", "iris", "intel(r) graphics")): score -= 900
        if "radeon(tm) graphics" in low and "rx" not in low and "pro" not in low: score -= 300
        if vram_bytes > 0: score += int((vram_bytes / (1024 ** 3)) * 120)
        return score

    def detect_gpu():
        reg_base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        reg_vram_by_name, reg_candidates = {}, []
        for idx in range(16):
            sub = f"{idx:04d}"
            desc = get_reg_str(f"{reg_base}\\{sub}", "DriverDesc")
            if not desc: continue
            dc = " ".join(desc.split())
            vram = max(_parse_reg_vram_bytes(get_reg_val(f"{reg_base}\\{sub}", "HardwareInformation.qwMemorySize")),
                       _parse_reg_vram_bytes(get_reg_val(f"{reg_base}\\{sub}", "HardwareInformation.MemorySize")))
            reg_vram_by_name[dc.lower()] = max(reg_vram_by_name.get(dc.lower(), 0), vram)
            reg_candidates.append((dc, vram))

        active_gpus, cf = [], (0x08000000 if os.name == "nt" else 0)
        try:
            ps_cmd = "powershell -NoProfile -ExecutionPolicy Bypass -Command \"Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,Status | ConvertTo-Json -Compress\""
            raw = subprocess.check_output(ps_cmd, shell=True, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4.0, creationflags=cf).decode("utf-8", "ignore").strip()
            if raw:
                parsed = _jloads(raw)
                items = [parsed] if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else [])
                for it in items:
                    if not isinstance(it, dict): continue
                    nm = " ".join(str(it.get("Name") or "").split())
                    if not nm or (str(it.get("Status") or "").lower() not in ("", "ok", "degraded")): continue
                    wmi_ram = max(0, int(it.get("AdapterRAM") or 0))
                    reg_ram = reg_vram_by_name.get(nm.lower(), 0)
                    if reg_ram == 0:
                        for rk, rv in reg_vram_by_name.items():
                            if nm.lower() in rk or rk in nm.lower(): reg_ram = max(reg_ram, rv)
                    active_gpus.append((nm, max(wmi_ram, reg_ram)))
        except Exception: pass

        if not active_gpus:
            try:
                raw = subprocess.check_output("wmic path win32_VideoController get Name,AdapterRAM /format:csv", shell=True, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.5, creationflags=cf).decode("utf-8", "ignore")
                for ln in raw.splitlines():
                    parts = [p.strip() for p in ln.split(",") if p.strip()]
                    if len(parts) >= 3 and parts[1].isdigit():
                        nm = " ".join(parts[2].split())
                        active_gpus.append((nm, max(int(parts[1]), reg_vram_by_name.get(nm.lower(), 0))))
            except Exception: pass

        pool = active_gpus if active_gpus else reg_candidates
        if not pool: return "Unknown GPU"
        best_nm, best_vram = max(pool, key=lambda x: _score_gpu(x[0], x[1]))
        if best_vram >= 512 * 1024 * 1024:
            gb = best_vram / (1024 ** 3)
            return f"{best_nm} ({f'{int(round(gb))} GB' if abs(gb - round(gb)) < 0.15 else f'{gb:.1f} GB'})"
        return best_nm

    def run_disk_benchmark():
        tmp, blk = ".otfc_bench.tmp", b"X" * (4 * 1024 * 1024)
        try:
            t0 = time.perf_counter()
            with open(tmp, "wb") as f:
                for _ in range(3): f.write(blk)
                f.flush(); os.fsync(f.fileno())
            return 12.0 / max(0.001, time.perf_counter() - t0)
        except Exception: return 85.0
        finally:
            if os.path.exists(tmp):
                try: os.remove(tmp)
                except Exception: pass

    def get_json_list():
        items = []
        for n in sorted(os.listdir(".")):
            if n.lower().endswith(".json") and os.path.isfile(n):
                try: items.append((n, os.path.getsize(n)))
                except OSError: pass
        return items

    def safe_replace(tmp_fn, dst_fn):
        for attempt in range(6):
            try: os.replace(tmp_fn, dst_fn); return
            except PermissionError:
                if attempt == 5: raise
                time.sleep(0.12)

    def detect_fnf_format(src_fn, io_buf):
        tail = ""
        with open(src_fn, "r", encoding="utf-8", errors="ignore", buffering=io_buf, newline="") as f:
            while True:
                ch = f.read(1024 * 1024)
                if not ch: break
                buf = tail + ch
                if '"sectionNotes"' in buf: return "section_notes"
                tail = buf[-32:] if len(buf) > 32 else buf
        try:
            if os.path.getsize(src_fn) <= 450 * 1024 * 1024:
                with open(src_fn, "rb", buffering=io_buf) as f:
                    data = _jloads(f.read())
                if isinstance(data, dict):
                    if isinstance(data.get("notes"), dict):
                        for v in data["notes"].values():
                            if isinstance(v, list): return "v_slice"
                    if isinstance(data.get("strumLines"), list): return "codename"
                    if isinstance(data.get("notes"), list) and data["notes"] and isinstance(data["notes"][0], list): return "flat_notes"
                    if isinstance(data.get("song"), dict):
                        sn = data["song"].get("notes")
                        if isinstance(sn, list) and sn and isinstance(sn[0], list): return "flat_notes"
        except Exception: pass
        return "section_notes"

    def find_arr_end_from(s, start):
        depth, in_s, esc = 0, False, False
        for i in range(start, len(s)):
            c = s[i]
            if esc: esc = False
            elif in_s:
                if c == "\\": esc = True
                elif c == '"': in_s = False
            else:
                if c == '"': in_s = True
                elif c == "[": depth += 1
                elif c == "]":
                    depth -= 1
                    if depth == 0: return i
        return -1

    def compact_json_frag(s):
        out, in_s, esc = [], False, False
        for ch in s:
            if esc: out.append(ch); esc = False
            elif ch == "\\" and in_s: out.append(ch); esc = True
            elif ch == '"': out.append(ch); in_s = not in_s
            elif in_s or not ch.isspace(): out.append(ch)
        return "".join(out)

    def is_fast_flat_slice(notes_slice):
        if "\\" in notes_slice or "{" in notes_slice: return False
        if '"' not in notes_slice:
            return notes_slice.endswith("]") and notes_slice.count("[") == notes_slice.count("]") and not NESTED_BRACKET_RE.search(notes_slice)
        segs = notes_slice.split('"')
        if len(segs) % 2 == 0: return False
        for q in segs[1::2]:
            if "[" in q or "]" in q: return False
        plain = "".join(segs[0::2])
        return plain.endswith("]") and plain.count("[") == plain.count("]") and not NESTED_BRACKET_RE.search(plain)

    def _find_section_notes_open(data, pos, dlen):
        sec_idx = data.find('"sectionNotes"', pos)
        if sec_idx == -1: return -1, -1, False
        if sec_idx > 0 and data[sec_idx - 1] == "\\": return sec_idx, sec_idx + 14, False
        after = sec_idx + 14
        while after < dlen and data[after] in " \t\r\n": after += 1
        if after == dlen: return sec_idx, -1, True
        if data[after] != ":": return sec_idx, after, False
        after += 1
        while after < dlen and data[after] in " \t\r\n": after += 1
        if after == dlen: return sec_idx, -1, True
        if data[after] != "[": return sec_idx, after, False
        return sec_idx, after + 1, False

    def _extract_flat_slice_sorted(notes_slice, sus_mode, keep_raw=False):
        if _fast_json is not None:
            try:
                arr = _fast_json.loads("[" + notes_slice + "]")
                items, raw_pass, prev_tm, unsorted = [], [], _NEG_INF, False
                _float, _append, _rp_app = float, items.append, raw_pass.append
                for n in arr:
                    if isinstance(n, list) and len(n) >= 3 and not isinstance(n[0], bool) and not isinstance(n[1], bool):
                        try:
                            tm = _float(n[0])
                            col = int(n[1]) if isinstance(n[1], int) else int(_float(n[1]))
                            n2 = n[2]
                            raw_sus = 0.0 if (n2 is None or isinstance(n2, bool)) else _float(n2)
                            sus = resolve_sustain(raw_sus, sus_mode)
                            if tm < prev_tm: unsorted = True
                            prev_tm = tm
                            _append((tm, col, raw_sus, sus, n) if keep_raw else (tm, col, raw_sus, sus))
                        except (ValueError, TypeError):
                            if keep_raw: _rp_app(n)
                    elif keep_raw: _rp_app(n)
                if unsorted and items: items.sort(key=lambda x: (x[0], x[1]))
                return items, raw_pass, True
            except Exception:
                pass

        items, raw_pass, prev_tm, unsorted = [], [], _NEG_INF, False
        _float, _append = float, items.append
        for rn in notes_slice.split("]")[:-1]:
            ob = 0 if rn.startswith("[") else rn.find("[")
            if ob == -1: continue
            inner = rn[ob + 1:]
            parts = inner.split(",", 3)
            if len(parts) >= 3:
                try:
                    tm, col, raw_sus = _float(parts[0]), _parse_col_field(parts[1]), _parse_sus_field(parts[2])
                    sus = resolve_sustain(raw_sus, sus_mode)
                    if tm < prev_tm: unsorted = True
                    prev_tm = tm
                    if keep_raw: _append((tm, col, raw_sus, sus, inner, parts, rn[ob:] + "]"))
                    else: _append((tm, col, raw_sus, sus))
                except ValueError:
                    if keep_raw: raw_pass.append("[" + inner + "]")
            elif keep_raw: raw_pass.append("[" + inner + "]")
        if unsorted and items: items.sort(key=lambda x: (x[0], x[1]))
        return items, raw_pass, False

    def quick_estimate_notes(fn, sz, io_buf):
        try: mtime = os.stat(fn).st_mtime
        except OSError: return 0, False
        cached = quick_notes_cache.get(fn)
        if cached and cached[0] == sz and cached[1] == mtime: return cached[2], cached[3]

        notes_est, is_exact = 0, False
        try:
            if sz == 0:
                notes_est, is_exact = 0, True
            elif sz <= 2 * 1024 * 1024:
                with open(fn, "rb") as f: raw_b = f.read()
                txt = raw_b.decode("utf-8-sig", "ignore")
                if '"sectionNotes"' in txt:
                    pos, dlen, cnt = 0, len(txt), 0
                    while pos < dlen:
                        si, ap, _ = _find_section_notes_open(txt, pos, dlen)
                        if si == -1: break
                        if txt[ap - 1] != "[": pos = ap; continue
                        en = find_arr_end_from(txt, ap - 1)
                        if en == -1: break
                        cnt += max(0, txt[ap:en].count("[")); pos = en + 1
                    notes_est, is_exact = cnt, True
                else:
                    obj = _jloads(raw_b)
                    if isinstance(obj, dict):
                        if isinstance(obj.get("notes"), dict): notes_est, is_exact = sum(len(v) for v in obj["notes"].values() if isinstance(v, list)), True
                        elif isinstance(obj.get("strumLines"), list): notes_est, is_exact = sum(len(sl.get("notes", [])) for sl in obj["strumLines"] if isinstance(sl, dict) and isinstance(sl.get("notes"), list)), True
                        elif isinstance(obj.get("notes"), list): notes_est, is_exact = len(obj["notes"]), True
            else:
                samp_sz = 512 * 1024
                with open(fn, "rb") as fb:
                    head_s = fb.read(min(samp_sz, sz)).decode("utf-8", "ignore")
                    fb.seek(sz // 2)
                    mid_b = fb.read(samp_sz)
                mid_s = mid_b.decode("utf-8", "ignore")
                if '"sectionNotes"' in head_s or "],[" in mid_s or "], [" in mid_s: notes_est = int(mid_s.count("[") * (sz / max(1, len(mid_b))))
                elif '"t":' in head_s: notes_est = int(mid_s.count('"t":') * (sz / max(1, len(mid_b))))
                elif '"time":' in head_s: notes_est = int(mid_s.count('"time":') * (sz / max(1, len(mid_b))))
        except Exception: pass
        quick_notes_cache[fn] = (sz, mtime, notes_est, is_exact)
        return notes_est, is_exact

    def quick_sample_curve(fn, sz):
        try: mtime = os.stat(fn).st_mtime
        except OSError: return [0.2] * 24, [1, 1, 1, 1]
        c = quick_curve_cache.get(fn)
        if c and c[0] == sz and c[1] == mtime: return c[2], c[3]
        bins, curve, lanes = 24, [0] * 24, [0, 0, 0, 0]
        try:
            if sz > 0:
                win = min(65536, max(4096, sz // bins))
                with open(fn, "rb") as fb:
                    for i in range(bins):
                        fb.seek(int((i / bins) * max(0, sz - win)))
                        txt = fb.read(win).decode("utf-8", "ignore")
                        cnt = txt.count("[") if ('"sectionNotes"' in txt or "],[" in txt or "], [" in txt or i > 0) else 0
                        if cnt == 0: cnt = txt.count('"t":') + txt.count('"time":')
                        curve[i] = cnt
                        for m in re.finditer(r",\s*([0-7])\s*,", txt[:8192]): lanes[int(m.group(1)) & 3] += 1
        except Exception: pass
        mx = max(curve) if curve else 0
        norm = [v / mx if mx > 0 else 0.08 for v in curve]
        if sum(lanes) == 0: lanes = [1, 1, 1, 1]
        quick_curve_cache[fn] = (sz, mtime, norm, lanes)
        return norm, lanes

    def update_exact_note_cache(fn, exact_notes):
        try:
            st = os.stat(fn)
            quick_notes_cache[fn] = (st.st_size, st.st_mtime, int(exact_notes), True)
        except OSError: pass

    # ---------- ОСНОВНОЙ ДВИЖОК СКАНИРОВАНИЯ И СЖАТИЯ ----------

    def calibrate_from_slots(slots, slot_raw_counts, total_notes, resolved_target, protect_finale, adaptive_spam, cache_out):
        if total_notes <= resolved_target or resolved_target <= 0:
            return {"need_verify": False, "ms_a": 0.0, "ms_b": 0.0, "total_notes": total_notes, "resolved_target": resolved_target, "cache": cache_out}
        active_pairs = [(slots[i], slot_raw_counts[i]) for i in range(len(slots)) if slots[i] and slot_raw_counts[i] > 0]
        if not active_pairs:
            return {"need_verify": True, "ms_a": 0.0, "ms_b": 0.0, "total_notes": total_notes, "resolved_target": resolved_target, "cache": cache_out}

        def sim_kept_weighted(ms_val):
            est_body = est_fin = 0.0
            for chunk_notes, raw_cnt in active_pairs:
                lt, prev_tm, burst, kept_b, kept_f = {}, _NEG_INF, 0, 0, 0
                lt_get = lt.get
                for tm, col, sus, nsec, is_fin in chunk_notes:
                    if nsec: lt.clear(); prev_tm, burst = _NEG_INF, 0
                    if adaptive_spam:
                        if prev_tm != _NEG_INF and abs(tm - prev_tm) <= 1.2:
                            if burst < 64: burst += 1
                        elif burst > 0: burst = max(0, burst - 2)
                        prev_tm = tm
                    eff = calc_effective_ms(ms_val, is_fin, burst >= 20, protect_finale, adaptive_spam)
                    if note_passes_ms(tm, lt_get(col, _NEG_INF), sus, eff):
                        lt[col] = tm
                        if is_fin: kept_f += 1
                        else: kept_b += 1
                sc = raw_cnt / len(chunk_notes)
                est_body += kept_b * sc; est_fin += kept_f * sc
            if protect_finale and est_body > 0 and est_fin > 0:
                return est_body + min(est_fin, max(resolved_target * 0.45, resolved_target - est_body))
            return est_body + est_fin

        if sim_kept_weighted(0.0001) <= resolved_target * 1.02:
            return {"need_verify": True, "ms_a": 0.0001, "ms_b": 0.0, "total_notes": total_notes, "resolved_target": resolved_target, "cache": cache_out}
        if sim_kept_weighted(5000.0) > resolved_target * 1.35:
            return {"need_verify": True, "ms_a": 0.0, "ms_b": 0.0, "total_notes": total_notes, "resolved_target": resolved_target, "cache": cache_out}

        goal = min(float(total_notes), resolved_target * 1.05)
        lo, hi = 0.0001, 5000.0
        for _ in range(26):
            mid = (lo + hi) * 0.5
            if sim_kept_weighted(mid) > goal: lo = mid
            else: hi = mid
        return {"need_verify": True, "ms_a": lo, "ms_b": max(0.0, lo * 0.30), "total_notes": total_notes, "resolved_target": resolved_target, "cache": cache_out}

    def smart_scan_section_notes(src_fn, src_sz, ram_p, protect_finale, sus_mode, cache_budget_left, progress_cb, force_full_parse=False):
        NUM_SLOTS, SLOT_CAP = 40, 2500
        slots, slot_raw_counts, slot_started = [[] for _ in range(NUM_SLOTS)], [0] * NUM_SLOTS, [False] * NUM_SLOTS
        chunk_chars, io_buf = ram_p["chunk_chars"], ram_p["io_buf"]
        cache_enabled = (src_sz <= cache_budget_left and cache_budget_left > 0)
        cached_chunks, cached_mem = [], 0
        full_parse = force_full_parse or (src_sz <= 80 * 1024 * 1024)
        total_notes = fin_orig = exact_sparse = exact_dense = sus_micro = sus_mid = sus_long = bytes_read = prev_tail_bytes = 0
        lane_counts, sec_counts, min_tm, max_tm, lt = [0, 0, 0, 0], {}, None, None, {}
        lt_get = lt.get
        tail, in_notes, new_sec_flag, last_ui = "", False, False, 0.0
        _float, _int, _sys_getsizeof = float, int, sys.getsizeof

        def _rec_note(tm, col, raw_sus, sus, slot, is_fin):
            nonlocal total_notes, fin_orig, exact_sparse, exact_dense, sus_micro, sus_mid, sus_long, min_tm, max_tm, new_sec_flag
            total_notes += 1
            if is_fin: fin_orig += 1
            slot_raw_counts[slot] += 1; lane_counts[col & 3] += 1
            if raw_sus >= 150.0: sus_long += 1
            elif raw_sus >= 50.0: sus_mid += 1
            elif raw_sus > 0.0: sus_micro += 1
            if min_tm is None or tm < min_tm: min_tm = tm
            if max_tm is None or tm > max_tm: max_tm = tm
            sk = _int(tm // 1000.0); sec_counts[sk] = sec_counts.get(sk, 0) + 1
            pa = lt_get(col, _NEG_INF)
            if (pa == _NEG_INF) or (tm >= pa and (tm - pa) >= 12.0): exact_sparse += 1
            else: exact_dense += 1
            if tm >= pa or pa == _NEG_INF: lt[col] = tm
            sl = slots[slot]
            if len(sl) < SLOT_CAP:
                nsec = new_sec_flag or (not slot_started[slot])
                slot_started[slot] = True; sl.append((tm, col, sus, nsec, is_fin)); new_sec_flag = False

        with open(src_fn, "r", encoding="utf-8", errors="ignore", buffering=io_buf, newline="") as fin:
            while True:
                raw_chunk = fin.read(chunk_chars)
                if not raw_chunk and not tail: break
                if cache_enabled and raw_chunk:
                    cached_mem += _sys_getsizeof(raw_chunk)
                    if cached_mem <= cache_budget_left: cached_chunks.append(raw_chunk)
                    else: cached_chunks.clear(); cache_enabled, cached_mem = False, 0

                chunk_bytes = len(raw_chunk) if raw_chunk.isascii() else len(raw_chunk.encode("utf-8"))
                bytes_read += chunk_bytes
                data = (tail + raw_chunk) if tail else raw_chunk
                data_bytes = prev_tail_bytes + chunk_bytes
                base_bytes = bytes_read - data_bytes
                dlen = len(data)
                byte_scale = data_bytes / max(1, dlen)
                finale_pos_70 = int((src_sz * 0.70 - base_bytes) / byte_scale)
                finale_pos = finale_pos_70 if protect_finale else dlen + 1
                tail, pos = "", 0

                while pos < dlen:
                    if not in_notes:
                        sec_idx, after_pos, need_more = _find_section_notes_open(data, pos, dlen)
                        if sec_idx == -1:
                            if raw_chunk:
                                kt = min(32, dlen - pos)
                                if kt > 0: tail = data[dlen - kt:]
                            break
                        if need_more:
                            if raw_chunk: tail = data[sec_idx:]
                            break
                        if data[after_pos - 1] != "[": pos = after_pos; continue
                        pos, in_notes, new_sec_flag = after_pos, True, True; lt.clear()
                    else:
                        while pos < dlen and data[pos] in " \t\r\n,": pos += 1
                        if pos == dlen: break
                        if data[pos] == "]": pos += 1; in_notes = False; continue
                        if data[pos] != "[":
                            sep = -1
                            for sym in (",", "]"):
                                p = data.find(sym, pos)
                                if p != -1 and (sep == -1 or p < sep): sep = p
                            if sep == -1:
                                if raw_chunk: tail = data[pos:]
                                break
                            if data[sep] == "]": in_notes = False
                            pos = sep + 1; continue

                        slot = max(0, min(NUM_SLOTS - 1, int(((base_bytes + pos * byte_scale) * NUM_SLOTS) / max(1, src_sz))))
                        m_end = SEC_END_RE.search(data, pos)
                        if m_end: slice_end, next_pos, sec_closed = m_end.start() + 1, m_end.end(), True
                        else:
                            last_end = data.rfind("]", pos)
                            if last_end == -1:
                                if raw_chunk: tail = data[pos:]
                                break
                            slice_end, next_pos, sec_closed = last_end + 1, last_end + 1, False

                        if protect_finale and pos < finale_pos < slice_end:
                            split_at = data.rfind("]", pos, finale_pos)
                            if split_at != -1 and split_at >= pos: slice_end, next_pos, sec_closed, is_fin = split_at + 1, split_at + 1, False, False
                            else: is_fin = True
                        else: is_fin = protect_finale and pos >= finale_pos

                        notes_slice = data[pos:slice_end]
                        if is_fast_flat_slice(notes_slice):
                            if not full_parse and len(slots[slot]) >= SLOT_CAP:
                                c_add = notes_slice.count("[")
                                total_notes += c_add
                                if pos >= finale_pos_70: fin_orig += c_add
                                slot_raw_counts[slot] += c_add
                            else:
                                parsed_items, _, _ = _extract_flat_slice_sorted(notes_slice, sus_mode, keep_raw=False)
                                for tm, col, raw_sus, sus in parsed_items:
                                    if col >= 0: _rec_note(tm, col, raw_sus, sus, slot, is_fin)
                            if sec_closed: in_notes = False
                            pos = next_pos
                        else:
                            en = find_arr_end_from(data, pos)
                            if en == -1:
                                if raw_chunk: tail = data[pos:]
                                break
                            note_raw, is_fin_s, pos = data[pos:en + 1], (protect_finale and pos >= finale_pos), en + 1
                            parts = note_raw[1:-1].split(",", 3)
                            if len(parts) >= 3:
                                try:
                                    tm, col = _float(parts[0]), _parse_col_field(parts[1])
                                    if col >= 0:
                                        rs = _parse_sus_field(parts[2])
                                        _rec_note(tm, col, rs, resolve_sustain(rs, sus_mode), slot, is_fin_s)
                                except ValueError: pass

                prev_tail_bytes = (len(tail) if tail.isascii() else len(tail.encode("utf-8"))) if tail else 0
                now = time.perf_counter()
                if now - last_ui >= 0.04 or not raw_chunk:
                    last_ui = now
                    progress_cb(min(100.0, (bytes_read / max(1, src_sz)) * 100.0), total_notes, len(cached_chunks) > 0)

        if full_parse: sparse_est, dense_est = exact_sparse, exact_dense
        else:
            sp_w = 0.0
            for idx_s in range(NUM_SLOTS):
                sl, rc = slots[idx_s], slot_raw_counts[idx_s]
                if not sl or rc <= 0: continue
                lt_s, sp_local = {}, 0
                for tm, col, _, nsec, _ in sl:
                    if nsec: lt_s.clear()
                    pa = lt_s.get(col, _NEG_INF)
                    if pa == _NEG_INF or (tm - pa) >= 12.0: sp_local += 1
                    if tm >= pa or pa == _NEG_INF: lt_s[col] = tm
                sp_w += rc * (sp_local / len(sl))
            sparse_est = min(total_notes, int(round(sp_w))); dense_est = max(0, total_notes - sparse_est)

        dur_sec = max(0.001, ((max_tm or 0.0) - (min_tm or 0.0)) / 1000.0) if max_tm is not None else 0.0
        peak_nps = max(sec_counts.values()) if sec_counts else 0
        if not full_parse and slots and sum(len(s) for s in slots) > 0:
            mx_sc = max((slot_raw_counts[i] / len(slots[i])) for i in range(NUM_SLOTS) if slots[i])
            if mx_sc > 1.5 and peak_nps > 0: peak_nps = int(peak_nps * min(mx_sc, 25.0))

        return {
            "total_notes": total_notes, "fin_orig": fin_orig, "sparse_notes": sparse_est, "dense_notes": dense_est,
            "lane_counts": lane_counts, "duration_sec": dur_sec, "peak_nps": peak_nps,
            "avg_nps": (total_notes / dur_sec) if (dur_sec > 0 and total_notes > 0) else 0.0,
            "sus_micro": sus_micro, "sus_mid": sus_mid, "sus_long": sus_long,
            "sec_counts": sec_counts, "min_tm": min_tm, "max_tm": max_tm,
            "slots": slots, "slot_raw_counts": slot_raw_counts,
            "cache": (cached_chunks if cache_enabled else None),
            "cache_mem": (cached_mem if cache_enabled else 0), "parsed_root": None,
        }

    def scan_and_sample(src_fn, src_sz, target_notes, target_pct, ram_p, protect_finale, adaptive_spam, sus_mode, progress_cb):
        res = smart_scan_section_notes(src_fn, src_sz, ram_p, protect_finale, sus_mode, ram_p["cache_limit"],
                                       lambda pct, tot_n, in_ram: progress_cb(1, "PHASE 1/3 • SCAN & SAMPLE", pct, int(src_sz * pct / 100.0), 0, tot_n, 0, in_ram, None))
        total_notes = res["total_notes"]
        resolved_target = max(1, int(round(total_notes * (target_pct / 100.0)))) if (target_pct is not None and total_notes > 0) else (0 if target_pct is not None else int(target_notes))
        cal = calibrate_from_slots(res["slots"], res["slot_raw_counts"], total_notes, resolved_target, protect_finale, adaptive_spam, res["cache"])
        cal["fin_orig"] = res["fin_orig"]
        return cal

    def count_surviving_dual(src_fn, src_sz, ms_a, ms_b, ram_p, protect_finale, adaptive_spam, sus_mode, cache_chunks, progress_cb):
        lt_a, lt_b, bins_a, bins_b = {}, {}, {}, {}
        lt_a_get, lt_b_get = lt_a.get, lt_b.get
        sp_ab = dn_ab = sp_af = dn_af = sp_bb = dn_bb = sp_bf = dn_bf = bytes_read = prev_tail_bytes = burst = 0
        tail, in_notes, prev_tm, last_ui = "", False, _NEG_INF, 0.0
        _float, _abs = float, abs
        from_ram = cache_chunks is not None
        fin = None if from_ram else open(src_fn, "r", encoding="utf-8", errors="ignore", buffering=ram_p["io_buf"], newline="")
        chunk_iter = iter(cache_chunks) if from_ram else None

        try:
            while True:
                raw_chunk = next(chunk_iter, "") if from_ram else fin.read(ram_p["chunk_chars"])
                if not raw_chunk and not tail: break
                chunk_bytes = len(raw_chunk) if raw_chunk.isascii() else len(raw_chunk.encode("utf-8"))
                bytes_read += chunk_bytes
                data = (tail + raw_chunk) if tail else raw_chunk
                data_bytes = prev_tail_bytes + chunk_bytes
                base_bytes = bytes_read - data_bytes
                dlen = len(data)
                finale_pos = int((src_sz * 0.70 - base_bytes) / (data_bytes / max(1, dlen))) if protect_finale else dlen + 1
                tail, pos = "", 0

                while pos < dlen:
                    if not in_notes:
                        sec_idx, after_pos, need_more = _find_section_notes_open(data, pos, dlen)
                        if sec_idx == -1:
                            if raw_chunk:
                                kt = min(32, dlen - pos)
                                if kt > 0: tail = data[dlen - kt:]
                            break
                        if need_more:
                            if raw_chunk: tail = data[sec_idx:]
                            break
                        if data[after_pos - 1] != "[": pos = after_pos; continue
                        pos, in_notes, prev_tm, burst = after_pos, True, _NEG_INF, 0
                        lt_a.clear(); lt_b.clear(); bins_a.clear(); bins_b.clear()
                    else:
                        while pos < dlen and data[pos] in " \t\r\n,": pos += 1
                        if pos == dlen: break
                        if data[pos] == "]": pos += 1; in_notes = False; continue
                        if data[pos] != "[":
                            sep = -1
                            for sym in (",", "]"):
                                p = data.find(sym, pos)
                                if p != -1 and (sep == -1 or p < sep): sep = p
                            if sep == -1:
                                if raw_chunk: tail = data[pos:]
                                break
                            if data[sep] == "]": in_notes = False
                            pos = sep + 1; continue

                        m_end = SEC_END_RE.search(data, pos)
                        if m_end: slice_end, next_pos, sec_closed = m_end.start() + 1, m_end.end(), True
                        else:
                            last_end = data.rfind("]", pos)
                            if last_end == -1:
                                if raw_chunk: tail = data[pos:]
                                break
                            slice_end, next_pos, sec_closed = last_end + 1, last_end + 1, False

                        if protect_finale and pos < finale_pos < slice_end:
                            split_at = data.rfind("]", pos, finale_pos)
                            if split_at != -1 and split_at >= pos: slice_end, next_pos, sec_closed, is_fin_sl = split_at + 1, split_at + 1, False, False
                            else: is_fin_sl = True
                        else: is_fin_sl = protect_finale and pos >= finale_pos

                        def _eval_one(tm, col, sus, is_f):
                            nonlocal prev_tm, burst, sp_ab, dn_ab, sp_af, dn_af, sp_bb, dn_bb, sp_bf, dn_bf
                            if adaptive_spam:
                                if prev_tm != _NEG_INF and _abs(tm - prev_tm) <= 1.2:
                                    if burst < 64: burst += 1
                                elif burst > 0: burst = max(0, burst - 2)
                                prev_tm = tm
                            in_hb = burst >= 20
                            ea = calc_effective_ms(ms_a, is_f, in_hb, protect_finale, adaptive_spam)
                            eb = calc_effective_ms(ms_b, is_f, in_hb, protect_finale, adaptive_spam)

                            pa = lt_a_get(col, _NEG_INF)
                            ooo_a = (pa != _NEG_INF and tm < pa)
                            if note_passes_ms(tm, pa, sus, ea) and (not ooo_a or _check_out_of_order_bin(bins_a, col, tm, ea)):
                                if tm >= pa or pa == _NEG_INF: lt_a[col] = tm
                                is_sp = (not ooo_a and (pa == _NEG_INF or (tm - pa) >= 12.0))
                                if is_f:
                                    if is_sp: sp_af += 1
                                    else: dn_af += 1
                                else:
                                    if is_sp: sp_ab += 1
                                    else: dn_ab += 1

                            pb = lt_b_get(col, _NEG_INF)
                            ooo_b = (pb != _NEG_INF and tm < pb)
                            if note_passes_ms(tm, pb, sus, eb) and (not ooo_b or _check_out_of_order_bin(bins_b, col, tm, eb)):
                                if tm >= pb or pb == _NEG_INF: lt_b[col] = tm
                                is_sp = (not ooo_b and (pb == _NEG_INF or (tm - pb) >= 12.0))
                                if is_f:
                                    if is_sp: sp_bf += 1
                                    else: dn_bf += 1
                                else:
                                    if is_sp: sp_bb += 1
                                    else: dn_bb += 1

                        notes_slice = data[pos:slice_end]
                        if is_fast_flat_slice(notes_slice):
                            parsed_items, _, _ = _extract_flat_slice_sorted(notes_slice, sus_mode, keep_raw=False)
                            for tm, col, _, sus in parsed_items:
                                if col >= 0: _eval_one(tm, col, sus, is_fin_sl)
                            if sec_closed: in_notes = False
                            pos = next_pos
                        else:
                            en = find_arr_end_from(data, pos)
                            if en == -1:
                                if raw_chunk: tail = data[pos:]
                                break
                            note_raw, is_fin_s, pos = data[pos:en + 1], (protect_finale and pos >= finale_pos), en + 1
                            parts = note_raw[1:-1].split(",", 3)
                            if len(parts) >= 3:
                                try:
                                    tm, col = _float(parts[0]), _parse_col_field(parts[1])
                                    if col >= 0: _eval_one(tm, col, resolve_sustain(_parse_sus_field(parts[2]), sus_mode), is_fin_s)
                                except ValueError: pass

                prev_tail_bytes = (len(tail) if tail.isascii() else len(tail.encode("utf-8"))) if tail else 0
                now = time.perf_counter()
                if now - last_ui >= 0.04 or not raw_chunk:
                    last_ui = now
                    pct = min(100.0, (bytes_read / max(1, src_sz)) * 100.0)
                    progress_cb(2, "PHASE 2/3 • VERIFY (RAM)" if from_ram else "PHASE 2/3 • VERIFY LIMIT", pct, bytes_read, 0, sp_ab + dn_ab + sp_af + dn_af, sp_bb + dn_bb + sp_bf + dn_bf, from_ram, None)
        finally:
            if fin is not None: fin.close()
        return (sp_ab, dn_ab, sp_af, dn_af), (sp_bb, dn_bb, sp_bf, dn_bf)

    def _collect_structured_tracks(root, fmt):
        tracks = []
        if fmt == "v_slice":
            nd = root.get("notes", {})
            for dk, arr in nd.items():
                if isinstance(arr, list): tracks.append((nd, dk, arr, "dict_t_d_l"))
        elif fmt == "codename":
            for sl in root.get("strumLines", []):
                if isinstance(sl, dict) and isinstance(sl.get("notes"), list): tracks.append((sl, "notes", sl["notes"], "dict_time_id_slen"))
        elif fmt == "flat_notes":
            if isinstance(root.get("notes"), list): tracks.append((root, "notes", root["notes"], "list_arr"))
            elif isinstance(root.get("song"), dict) and isinstance(root["song"].get("notes"), list): tracks.append((root["song"], "notes", root["song"]["notes"], "list_arr"))
        return tracks

    def _read_structured_note(item, kind, sus_mode):
        if kind == "dict_t_d_l" and isinstance(item, dict) and "t" in item and "d" in item:
            rs = float(item.get("l") or 0.0)
            return float(item["t"]), _parse_col_field(item["d"]), rs, resolve_sustain(rs, sus_mode)
        if kind == "dict_time_id_slen" and isinstance(item, dict) and "time" in item and "id" in item:
            rs = float(item.get("sLen") or 0.0)
            return float(item["time"]), _parse_col_field(item["id"]), rs, resolve_sustain(rs, sus_mode)
        if kind == "list_arr" and isinstance(item, list) and len(item) >= 3:
            rs = 0.0 if item[2] is None else float(item[2])
            return float(item[0]), _parse_col_field(item[1]), rs, resolve_sustain(rs, sus_mode)
        return None

    def _apply_structured_sustain_zero(item, kind):
        if kind == "dict_t_d_l" and "l" in item: item["l"] = 0
        elif kind == "dict_time_id_slen" and "sLen" in item: item["sLen"] = 0
        elif isinstance(item, list) and len(item) >= 3: item[2] = 0

    def smart_scan_structured(src_fn, src_sz, fmt, ram_p, sus_mode, keep_root=True):
        with open(src_fn, "rb", buffering=ram_p["io_buf"]) as f:
            root = _jloads(f.read())
        total_notes = sparse_notes = dense_notes = sus_micro = sus_mid = sus_long = 0
        lane_counts, sec_counts, min_tm, max_tm = [0, 0, 0, 0], {}, None, None

        for _, _, arr, kind in _collect_structured_tracks(root, fmt):
            notes_tmp = [p[:3] for item in arr for p in (_read_structured_note(item, kind, sus_mode),) if p and p[1] >= 0]
            notes_tmp.sort(key=lambda x: (x[0], x[1]))
            lt = {}
            for tm, col, rs in notes_tmp:
                total_notes += 1; lane_counts[col & 3] += 1
                if rs >= 150.0: sus_long += 1
                elif rs >= 50.0: sus_mid += 1
                elif rs > 0.0: sus_micro += 1
                if min_tm is None or tm < min_tm: min_tm = tm
                if max_tm is None or tm > max_tm: max_tm = tm
                sk = int(tm // 1000.0); sec_counts[sk] = sec_counts.get(sk, 0) + 1
                pa = lt.get(col, _NEG_INF)
                if pa == _NEG_INF or (tm - pa) >= 12.0: sparse_notes += 1
                else: dense_notes += 1
                lt[col] = tm

        dur_sec = max(0.001, ((max_tm or 0.0) - (min_tm or 0.0)) / 1000.0) if max_tm is not None else 0.0
        peak_nps = max(sec_counts.values()) if sec_counts else 0
        fin_tm = (max_tm * 0.70) if max_tm else _NEG_INF
        fin_orig = sum(cnt for sk, cnt in sec_counts.items() if fin_tm != _NEG_INF and (sk * 1000.0) >= fin_tm)
        return {
            "total_notes": total_notes, "fin_orig": fin_orig, "sparse_notes": sparse_notes, "dense_notes": dense_notes,
            "lane_counts": lane_counts, "duration_sec": dur_sec, "peak_nps": peak_nps,
            "avg_nps": (total_notes / dur_sec) if (dur_sec > 0 and total_notes > 0) else 0.0,
            "sus_micro": sus_micro, "sus_mid": sus_mid, "sus_long": sus_long,
            "sec_counts": sec_counts, "min_tm": min_tm, "max_tm": max_tm,
            "slots": None, "slot_raw_counts": None, "cache": None,
            "cache_mem": sys.getsizeof(root) if keep_root else 0, "parsed_root": root if keep_root else None,
        }

    def run_structured_compression(fn, src_fn, src_sz, tmp_fn, fmt, preset, ram_p, protect_finale, adaptive_spam, sus_mode, cb_maker, exact_target_override=None, cached_root=None):
        t_start = time.perf_counter()
        cb1 = cb_maker(t_start)
        cb1(1, f"PHASE 1/3 • READ {fmt.upper()}", 15.0, 0, 0, 0, 0, cached_root is not None, None)

        if cached_root is not None: root = cached_root
        else:
            with open(src_fn, "rb", buffering=ram_p["io_buf"]) as f:
                root = _jloads(f.read())

        parsed_tracks, total_notes, max_tm = [], 0, 0.0
        for parent, key, arr, kind in _collect_structured_tracks(root, fmt):
            notes, passthru = [], []
            for item in arr:
                p = _read_structured_note(item, kind, sus_mode)
                if p is None or p[1] < 0: passthru.append(item)
                else:
                    notes.append((p[0], p[1], p[2], p[3], item)); total_notes += 1
                    if p[0] > max_tm: max_tm = p[0]
            notes.sort(key=lambda x: (x[0], x[1]))
            parsed_tracks.append((parent, key, kind, notes, passthru))

        finale_tm = max_tm * 0.70 if (protect_finale and max_tm > 0) else _NEG_INF
        fin_orig = sum(1 for _, _, _, nts, _ in parsed_tracks for tm, *_ in nts if finale_tm != _NEG_INF and tm >= finale_tm)
        cb1(1, f"PHASE 1/3 • ANALYZE ({fmt.upper()})", 100.0, src_sz, 0, total_notes, 0, True, None)

        target_cap = None
        if exact_target_override is not None: target_cap = int(exact_target_override)
        elif preset.get("target_notes") is not None: target_cap = int(preset["target_notes"])
        elif preset.get("target_pct") is not None: target_cap = max(1, int(round(total_notes * (preset["target_pct"] / 100.0)))) if total_notes > 0 else 0
        elif preset.get("custom"):
            if custom_cfg["mode"] == "target_notes": target_cap = int(custom_cfg["value"])
            elif custom_cfg["mode"] == "target_pct": target_cap = max(1, int(round(total_notes * (custom_cfg["value"] / 100.0)))) if total_notes > 0 else 0

        def eval_ms(ms_val):
            sp_b = dn_b = sp_f = dn_f = 0
            for _, _, _, notes, _ in parsed_tracks:
                lt, prev_tm, burst = {}, _NEG_INF, 0
                lt_get = lt.get
                for tm, col, _, sus, _ in notes:
                    if adaptive_spam:
                        if prev_tm != _NEG_INF and abs(tm - prev_tm) <= 1.2:
                            if burst < 64: burst += 1
                        elif burst > 0: burst = max(0, burst - 2)
                        prev_tm = tm
                    is_fin = protect_finale and finale_tm != _NEG_INF and tm >= finale_tm
                    eff = calc_effective_ms(ms_val, is_fin, burst >= 20, protect_finale, adaptive_spam)
                    pa = lt_get(col, _NEG_INF)
                    if note_passes_ms(tm, pa, sus, eff):
                        lt[col] = tm
                        is_sp = (pa == _NEG_INF or (tm - pa) >= 12.0)
                        if is_fin:
                            if is_sp: sp_f += 1
                            else: dn_f += 1
                        else:
                            if is_sp: sp_b += 1
                            else: dn_b += 1
            return sp_b, dn_b, sp_f, dn_f

        thin_body, thin_fin = ("none", 0, 1), ("none", 0, 1)
        if target_cap is not None:
            if total_notes <= target_cap or target_cap <= 0: ms = 0.0
            else:
                cb2 = cb_maker(time.perf_counter())
                lo, hi = 0.0001, 5000.0
                for step_i in range(26):
                    mid = (lo + hi) * 0.5
                    sb, db, sf, df = eval_ms(mid)
                    kb, kf = sb + db, sf + df
                    est = (kb + min(kf, max(target_cap * 0.45, target_cap - kb))) if (protect_finale and kb > 0 and kf > 0) else (kb + kf)
                    if est > target_cap: lo = mid
                    else: hi = mid
                    if step_i % 6 == 0: cb2(2, "PHASE 2/3 • CALIBRATE", (step_i / 26.0) * 100.0, src_sz, 0, kb + kf, target_cap, True, None)
                ms = lo
                sb, db, sf, df = eval_ms(ms)
                if sb + db + sf + df < target_cap: ms = 0.0; sb, db, sf, df = eval_ms(0.0)
                thin_body, thin_fin = compute_two_zone_trimmers(total_notes, fin_orig, sb, db, sf, df, target_cap, protect_finale)
                cb2(2, "PHASE 2/3 • VERIFIED", 100.0, src_sz, 0, sb + db + sf + df, target_cap, True, None)
        else:
            ms = ((4000.0 / custom_cfg["value"]) if custom_cfg["mode"] == "nps" else custom_cfg["value"]) if preset.get("custom") else preset["ms"]

        tot_out, lane_counts, acc_b, acc_f = 0, [0, 0, 0, 0], 0, 0
        tb_m, tb_t, tb_d = thin_body; tf_m, tf_t, tf_d = thin_fin
        cb3 = cb_maker(time.perf_counter())

        for parent, key, kind, notes, passthru in parsed_tracks:
            lt, prev_tm, burst, out_arr = {}, _NEG_INF, 0, list(passthru)
            lt_get = lt.get
            for tm, col, raw_sus, sus, item in notes:
                if adaptive_spam:
                    if prev_tm != _NEG_INF and abs(tm - prev_tm) <= 1.2:
                        if burst < 64: burst += 1
                    elif burst > 0: burst = max(0, burst - 2)
                    prev_tm = tm
                is_fin = protect_finale and finale_tm != _NEG_INF and tm >= finale_tm
                eff = calc_effective_ms(ms, is_fin, burst >= 20, protect_finale, adaptive_spam)
                prev_col_tm = lt_get(col, _NEG_INF)
                if note_passes_ms(tm, prev_col_tm, sus, eff):
                    lt[col] = tm
                    is_sparse = (prev_col_tm == _NEG_INF or (tm - prev_col_tm) >= 12.0)
                    keep = True
                    if is_fin:
                        if tf_m == "all" or (tf_m == "dense_only" and not is_sparse):
                            acc_f += tf_t
                            if acc_f >= tf_d: acc_f -= tf_d
                            else: keep = False
                    elif tb_m == "all" or (tb_m == "dense_only" and not is_sparse):
                        acc_b += tb_t
                        if acc_b >= tb_d: acc_b -= tb_d
                        else: keep = False
                    if keep:
                        if raw_sus > 0.0 and sus == 0.0: _apply_structured_sustain_zero(item, kind)
                        out_arr.append(item); tot_out += 1; lane_counts[col & 3] += 1
            parent[key] = out_arr

        cb3(3, "PHASE 3/3 • WRITE FAST JSON", 65.0, src_sz, 0, total_notes, tot_out, True, lane_counts)
        dumped_b = _jdumps_bytes(root, pretty=False)
        with open(tmp_fn, "wb", buffering=ram_p["io_buf"]) as fout:
            fout.write(dumped_b)
        cb3(3, "PHASE 3/3 • WRITE FAST JSON", 100.0, src_sz, len(dumped_b), total_notes, tot_out, True, lane_counts)
        safe_replace(tmp_fn, fn)
        new_sz = os.path.getsize(fn)
        update_exact_note_cache(fn, tot_out)
        return fn, src_sz, new_sz, total_notes, tot_out, max(0.0, (1.0 - (new_sz / max(1, src_sz))) * 100.0), time.perf_counter() - t_start, fmt

    def run_core_compression(
        fn, preset, ram_p, make_bak, protect_finale, adaptive_spam, sus_mode,
        lang, exact_target_override=None, pre_scan=None, progress_hook=None
    ):
        bak_fn, tmp_fn = fn + ".bak", fn + ".tmp"
        init_src = bak_fn if (make_bak and os.path.exists(bak_fn)) else fn
        init_sz = os.path.getsize(init_src)
        known_n = pre_scan["total_notes"] if pre_scan else quick_estimate_notes(init_src, init_sz, ram_p["io_buf"])[0]
        bot.push(tr(lang, "bot_scan_1"), "cyan")
        bot.react_notes(known_n, True, lang, ctx_key=f"proc:{fn}")

        target_cap = target_pct = None
        if exact_target_override is not None: target_cap = int(exact_target_override)
        elif preset.get("target_notes") is not None: target_cap = int(preset["target_notes"])
        elif preset.get("target_pct") is not None: target_pct = float(preset["target_pct"])
        elif preset.get("custom"):
            if custom_cfg["mode"] == "target_notes": target_cap = int(custom_cfg["value"])
            elif custom_cfg["mode"] == "target_pct": target_pct = float(custom_cfg["value"])

        cache_chunks = pre_scan.get("cache") if pre_scan else None
        phase_announced = {1: True}

        def emit(p_num, phase_title, pct, r_bytes, w_bytes, n_in, n_out, in_ram=False, lanes=None, phase_t0=None, src_sz_cur=init_sz, src_tag="direct"):
            if p_num not in phase_announced:
                phase_announced[p_num] = True
                if p_num == 2: bot.push(tr(lang, "bot_phase_2"), "cyan")
                elif p_num == 3: bot.push(tr(lang, "bot_phase_3"), "green")
            if n_in > 0: bot.react_notes(max(n_in, known_n), True, lang, ctx_key=f"proc:{fn}")
            if progress_hook:
                progress_hook({
                    "phase_num": p_num, "phase_title": phase_title, "phase_pct": pct,
                    "bytes_read": r_bytes, "bytes_written": w_bytes, "tot_in": n_in, "tot_out": n_out,
                    "in_ram_cache": in_ram, "in_hard_zone": (protect_finale and pct >= 70.0),
                    "lane_counts": (list(lanes) if lanes else None),
                    "target_cap": target_cap, "known_notes": max(known_n, n_in),
                    "src_sz": src_sz_cur, "src_tag": src_tag, "phase_t0": phase_t0,
                })

        try:
            if make_bak:
                if not os.path.exists(bak_fn):
                    t_bak = time.perf_counter()
                    copy_with_progress(fn, bak_fn, ram_p["io_buf"], lambda p, rb: emit(1, "COPYING TO .BAK...", p, rb, 0, 0, 0, False, None, t_bak, init_sz, "creating .bak..."))
                src_fn, src_tag = bak_fn, ".bak"
            else:
                src_fn, src_tag = fn, "direct"

            src_sz = os.path.getsize(src_fn)

            def mk_cb(phase_t0):
                def _cb(p_num, phase_title, pct, r_bytes, w_bytes, n_in, n_out, in_ram=False, lanes=None):
                    emit(p_num, phase_title, pct, r_bytes, w_bytes, n_in, n_out, in_ram, lanes, phase_t0, src_sz, src_tag)
                return _cb

            fmt = pre_scan["fmt"] if (pre_scan and pre_scan.get("fmt")) else detect_fnf_format(src_fn, ram_p["io_buf"])
            if fmt in ("v_slice", "codename", "flat_notes"):
                return run_structured_compression(
                    fn, src_fn, src_sz, tmp_fn, fmt, preset, ram_p, protect_finale, adaptive_spam, sus_mode,
                    mk_cb, exact_target_override=target_cap, cached_root=(pre_scan.get("parsed_root") if pre_scan else None)
                )

            thin_body, thin_fin = ("none", 0, 1), ("none", 0, 1)
            lane_counts = [0, 0, 0, 0]

            if target_cap is not None or target_pct is not None:
                if pre_scan is not None and pre_scan.get("slots") is not None:
                    total_n, fin_orig = pre_scan["total_notes"], pre_scan.get("fin_orig", 0)
                    resolved_t = target_cap if target_cap is not None else max(1, int(round(total_n * (target_pct / 100.0))))
                    cal = calibrate_from_slots(pre_scan["slots"], pre_scan["slot_raw_counts"], total_n, resolved_t, protect_finale, adaptive_spam, cache_chunks)
                    mk_cb(time.perf_counter())(1, "PHASE 1/3 • PRE-SCAN READY", 100.0, src_sz, 0, total_n, 0, cache_chunks is not None, None)
                else:
                    cal = scan_and_sample(src_fn, src_sz, target_cap or 0, target_pct, ram_p, protect_finale, adaptive_spam, sus_mode, mk_cb(time.perf_counter()))
                    cache_chunks, fin_orig = cal["cache"], cal.get("fin_orig", 0)
                target_cap = cal["resolved_target"]
                known_n = cal["total_notes"]

                if cal["total_notes"] <= target_cap or target_cap <= 0:
                    ms = 0.0
                else:
                    (sp_ab, dn_ab, sp_af, dn_af), (sp_bb, dn_bb, sp_bf, dn_bf) = count_surviving_dual(
                        src_fn, src_sz, cal["ms_a"], cal["ms_b"], ram_p, protect_finale, adaptive_spam, sus_mode, cache_chunks, mk_cb(time.perf_counter())
                    )
                    if (sp_ab + dn_ab + sp_af + dn_af) >= target_cap:
                        ms, sb, db, sf, df = cal["ms_a"], sp_ab, dn_ab, sp_af, dn_af
                    elif (sp_bb + dn_bb + sp_bf + dn_bf) >= target_cap:
                        ms, sb, db, sf, df = cal["ms_b"], sp_bb, dn_bb, sp_bf, dn_bf
                    else:
                        ms = 0.0
                        (sb, db, sf, df), _ = count_surviving_dual(src_fn, src_sz, 0.0, 0.0, ram_p, protect_finale, adaptive_spam, sus_mode, cache_chunks, mk_cb(time.perf_counter()))
                    thin_body, thin_fin = compute_two_zone_trimmers(cal["total_notes"], fin_orig, sb, db, sf, df, target_cap, protect_finale)
            else:
                ms = ((4000.0 / custom_cfg["value"]) if custom_cfg["mode"] == "nps" else custom_cfg["value"]) if preset.get("custom") else preset["ms"]

            from_ram = cache_chunks is not None
            write_title = ("PHASE 3/3 • WRITE (RAM/FAST)" if from_ram else "PHASE 3/3 • WRITE FAST") if target_cap is not None else "STREAM OPTIMIZE & WRITE"
            tb_m, tb_t, tb_d = thin_body; tf_m, tf_t, tf_d = thin_fin

            tot_in = tot_out = bytes_read = bytes_written = prev_tail_bytes = acc_b = acc_f = burst = 0
            last_time, col_bins = {}, {}
            lt_get = last_time.get
            tail, in_notes, first_in_sec, prev_tm, last_ui = "", False, True, _NEG_INF, 0.0
            t_write = time.perf_counter()
            write_cb = mk_cb(t_write)
            fast_copy_mode = (ms <= 0.0 and tb_m == "none" and tf_m == "none" and sus_mode == 0)
            _float = float

            fin = None if from_ram else open(src_fn, "r", encoding="utf-8", errors="ignore", buffering=ram_p["io_buf"], newline="")
            chunk_iter = iter(cache_chunks) if from_ram else None

            try:
                with open(tmp_fn, "wb", buffering=ram_p["io_buf"]) as fout:
                    while True:
                        raw_chunk = next(chunk_iter, "") if from_ram else fin.read(ram_p["chunk_chars"])
                        if not raw_chunk and not tail: break
                        chunk_bytes = len(raw_chunk) if raw_chunk.isascii() else len(raw_chunk.encode("utf-8"))
                        bytes_read += chunk_bytes
                        data = (tail + raw_chunk) if tail else raw_chunk
                        data_bytes = prev_tail_bytes + chunk_bytes
                        base_bytes = bytes_read - data_bytes
                        dlen = len(data)
                        finale_pos = int((src_sz * 0.70 - base_bytes) / (data_bytes / max(1, dlen))) if protect_finale else dlen + 1
                        tail, out_batch, pos = "", [], 0
                        out_append = out_batch.append

                        while pos < dlen:
                            if not in_notes:
                                sec_idx, after_pos, need_more = _find_section_notes_open(data, pos, dlen)
                                if sec_idx == -1:
                                    if raw_chunk:
                                        kt = min(32, dlen - pos)
                                        if kt > 0: out_append(data[pos:dlen - kt].encode("utf-8")); tail = data[dlen - kt:]
                                    else: out_append(data[pos:].encode("utf-8"))
                                    break
                                if need_more:
                                    if raw_chunk: out_append(data[pos:sec_idx].encode("utf-8")); tail = data[sec_idx:]
                                    else: out_append(data[pos:].encode("utf-8"))
                                    break
                                out_append(data[pos:after_pos].encode("utf-8"))
                                pos = after_pos
                                if data[after_pos - 1] == "[":
                                    in_notes, first_in_sec, prev_tm, burst = True, True, _NEG_INF, 0
                                    last_time.clear(); col_bins.clear()
                            else:
                                while pos < dlen and data[pos] in " \t\r\n,": pos += 1
                                if pos == dlen: break
                                if data[pos] == "]": out_append(b"]"); pos += 1; in_notes = False; continue
                                if data[pos] != "[":
                                    sep = -1
                                    for sym in (",", "]"):
                                        p = data.find(sym, pos)
                                        if p != -1 and (sep == -1 or p < sep): sep = p
                                    if sep == -1:
                                        if raw_chunk: tail = data[pos:]
                                        else: out_append(data[pos:].encode("utf-8"))
                                        break
                                    item = data[pos:sep].strip()
                                    if item:
                                        if not first_in_sec: out_append(b",")
                                        out_append(item.encode("utf-8")); first_in_sec = False
                                    if data[sep] == "]": out_append(b"]"); in_notes = False
                                    pos = sep + 1; continue

                                m_end = SEC_END_RE.search(data, pos)
                                if m_end: slice_end, next_pos, sec_closed = m_end.start() + 1, m_end.end(), True
                                else:
                                    last_end = data.rfind("]", pos)
                                    if last_end == -1:
                                        if raw_chunk: tail = data[pos:]
                                        else: out_append(data[pos:].encode("utf-8"))
                                        break
                                    slice_end, next_pos, sec_closed = last_end + 1, last_end + 1, False

                                if protect_finale and pos < finale_pos < slice_end:
                                    split_at = data.rfind("]", pos, finale_pos)
                                    if split_at != -1 and split_at >= pos: slice_end, next_pos, sec_closed, is_fin_sl = split_at + 1, split_at + 1, False, False
                                    else: is_fin_sl = True
                                else: is_fin_sl = protect_finale and pos >= finale_pos

                                def _keep_zone_note(is_f, is_sp):
                                    nonlocal acc_b, acc_f
                                    if is_f:
                                        if tf_m == "all" or (tf_m == "dense_only" and not is_sp):
                                            acc_f += tf_t
                                            if acc_f >= tf_d: acc_f -= tf_d; return True
                                            return False
                                        return True
                                    if tb_m == "all" or (tb_m == "dense_only" and not is_sp):
                                        acc_b += tb_t
                                        if acc_b >= tb_d: acc_b -= tb_d; return True
                                        return False
                                    return True

                                notes_slice = data[pos:slice_end]
                                if is_fast_flat_slice(notes_slice):
                                    has_q = '"' in notes_slice
                                    is_compact = not (" " in notes_slice or "\n" in notes_slice or "\t" in notes_slice or "\r" in notes_slice)
                                    if fast_copy_mode and (is_compact or not has_q):
                                        cnt = notes_slice.count("[")
                                        if not first_in_sec: out_append(b",")
                                        out_append((notes_slice if is_compact else notes_slice.translate(WS_DEL_TRANS)).encode("utf-8"))
                                        first_in_sec = False; tot_in += cnt; tot_out += cnt
                                        avg_add = cnt // 4
                                        lane_counts[0] += avg_add + (cnt % 4); lane_counts[1] += avg_add; lane_counts[2] += avg_add; lane_counts[3] += avg_add
                                        if sec_closed: out_append(b"]"); in_notes = False
                                        pos = next_pos; continue

                                    parsed_items, raw_pass, used_fast = _extract_flat_slice_sorted(notes_slice, sus_mode, keep_raw=True)
                                    if used_fast:
                                        kept_objs = []; kept_app = kept_objs.append
                                        for rp_obj in raw_pass:
                                            if not first_in_sec: out_append(b",")
                                            out_append(_jdumps_bytes(rp_obj)); first_in_sec = False
                                        for tm, col, raw_sus, sus, n_obj in parsed_items:
                                            if col < 0:
                                                if not first_in_sec: out_append(b",")
                                                out_append(_jdumps_bytes(n_obj)); first_in_sec = False; continue
                                            tot_in += 1
                                            if adaptive_spam:
                                                if prev_tm != _NEG_INF and abs(tm - prev_tm) <= 1.2:
                                                    if burst < 64: burst += 1
                                                elif burst > 0: burst = max(0, burst - 2)
                                                prev_tm = tm
                                            eff_ms = calc_effective_ms(ms, is_fin_sl, burst >= 20, protect_finale, adaptive_spam)
                                            prev_col_tm = lt_get(col, _NEG_INF)
                                            ooo = (prev_col_tm != _NEG_INF and tm < prev_col_tm)
                                            if note_passes_ms(tm, prev_col_tm, sus, eff_ms) and (not ooo or _check_out_of_order_bin(col_bins, col, tm, eff_ms)):
                                                if tm >= prev_col_tm or prev_col_tm == _NEG_INF: last_time[col] = tm
                                                is_sparse = (not ooo and (prev_col_tm == _NEG_INF or (tm - prev_col_tm) >= 12.0))
                                                if _keep_zone_note(is_fin_sl, is_sparse):
                                                    if raw_sus > 0.0 and sus == 0.0: n_obj[2] = 0
                                                    kept_app(n_obj); tot_out += 1; lane_counts[col & 3] += 1
                                        if kept_objs:
                                            if not first_in_sec: out_append(b",")
                                            out_append(_jdumps_bytes(kept_objs)[1:-1]); first_in_sec = False
                                    else:
                                        for rp in raw_pass:
                                            if not first_in_sec: out_append(b",")
                                            out_append(rp.encode("utf-8")); first_in_sec = False
                                        for tm, col, raw_sus, sus, inner, parts, raw_note_str in parsed_items:
                                            if col < 0:
                                                if not first_in_sec: out_append(b",")
                                                out_append((compact_json_frag("[" + inner + "]") if (has_q and '"' in inner) else raw_note_str).encode("utf-8"))
                                                first_in_sec = False; continue
                                            tot_in += 1
                                            if adaptive_spam:
                                                if prev_tm != _NEG_INF and abs(tm - prev_tm) <= 1.2:
                                                    if burst < 64: burst += 1
                                                elif burst > 0: burst = max(0, burst - 2)
                                                prev_tm = tm
                                            eff_ms = calc_effective_ms(ms, is_fin_sl, burst >= 20, protect_finale, adaptive_spam)
                                            prev_col_tm = lt_get(col, _NEG_INF)
                                            ooo = (prev_col_tm != _NEG_INF and tm < prev_col_tm)
                                            if note_passes_ms(tm, prev_col_tm, sus, eff_ms) and (not ooo or _check_out_of_order_bin(col_bins, col, tm, eff_ms)):
                                                if tm >= prev_col_tm or prev_col_tm == _NEG_INF: last_time[col] = tm
                                                is_sparse = (not ooo and (prev_col_tm == _NEG_INF or (tm - prev_col_tm) >= 12.0))
                                                if _keep_zone_note(is_fin_sl, is_sparse):
                                                    if not first_in_sec: out_append(b",")
                                                    if raw_sus > 0.0 and sus == 0.0:
                                                        parts[2] = "0"
                                                        s_out = compact_json_frag("[" + ",".join(parts) + "]") if (has_q and '"' in inner) else (f"[{parts[0].strip()},{parts[1].strip()},0]" if len(parts) == 3 else "[" + ",".join(p.strip() for p in parts) + "]")
                                                    elif is_compact: s_out = raw_note_str
                                                    elif has_q and '"' in inner: s_out = compact_json_frag("[" + inner + "]")
                                                    elif len(parts) == 3: s_out = f"[{parts[0].strip()},{parts[1].strip()},{parts[2].strip()}]"
                                                    else: s_out = "[" + ",".join(p.strip() for p in parts) + "]"
                                                    out_append(s_out.encode("utf-8")); first_in_sec = False; tot_out += 1; lane_counts[col & 3] += 1

                                    if sec_closed: out_append(b"]"); in_notes = False
                                    pos = next_pos
                                else:
                                    en = find_arr_end_from(data, pos)
                                    if en == -1:
                                        if raw_chunk: tail = data[pos:]
                                        else: out_append(data[pos:].encode("utf-8"))
                                        break
                                    note_raw, is_fin_s, pos = data[pos:en + 1], (protect_finale and pos >= finale_pos), en + 1
                                    parts = note_raw[1:-1].split(",", 3)
                                    if len(parts) >= 3:
                                        try:
                                            tm, col = _float(parts[0]), _parse_col_field(parts[1])
                                            if col < 0:
                                                if not first_in_sec: out_append(b",")
                                                out_append(compact_json_frag(note_raw).encode("utf-8")); first_in_sec = False; continue
                                            raw_sus = _parse_sus_field(parts[2])
                                            sus = resolve_sustain(raw_sus, sus_mode); tot_in += 1
                                            if adaptive_spam:
                                                if prev_tm != _NEG_INF and abs(tm - prev_tm) <= 1.2:
                                                    if burst < 64: burst += 1
                                                elif burst > 0: burst = max(0, burst - 2)
                                                prev_tm = tm
                                            eff_s = calc_effective_ms(ms, is_fin_s, burst >= 20, protect_finale, adaptive_spam)
                                            prev_col_tm = lt_get(col, _NEG_INF)
                                            ooo = (prev_col_tm != _NEG_INF and tm < prev_col_tm)
                                            if note_passes_ms(tm, prev_col_tm, sus, eff_s) and (not ooo or _check_out_of_order_bin(col_bins, col, tm, eff_s)):
                                                if tm >= prev_col_tm or prev_col_tm == _NEG_INF: last_time[col] = tm
                                                is_sparse = (not ooo and (prev_col_tm == _NEG_INF or (tm - prev_col_tm) >= 12.0))
                                                if _keep_zone_note(is_fin_s, is_sparse):
                                                    if not first_in_sec: out_append(b",")
                                                    if raw_sus > 0.0 and sus == 0.0:
                                                        parts[2] = "0"; out_append(compact_json_frag("[" + ",".join(parts) + "]").encode("utf-8"))
                                                    else: out_append(compact_json_frag(note_raw).encode("utf-8"))
                                                    first_in_sec = False; tot_out += 1; lane_counts[col & 3] += 1
                                        except ValueError:
                                            if not first_in_sec: out_append(b",")
                                            out_append(note_raw.encode("utf-8")); first_in_sec = False
                                    else:
                                        if not first_in_sec: out_append(b",")
                                        out_append(note_raw.encode("utf-8")); first_in_sec = False

                        prev_tail_bytes = (len(tail) if tail.isascii() else len(tail.encode("utf-8"))) if tail else 0
                        joined = b"".join(out_batch); fout.write(joined); bytes_written += len(joined)
                        now = time.perf_counter()
                        if now - last_ui >= 0.04 or not raw_chunk:
                            last_ui = now
                            write_cb(3, write_title, min(100.0, (bytes_read / max(1, src_sz)) * 100.0), bytes_read, bytes_written, tot_in, tot_out, from_ram, lane_counts)
                write_cb(3, write_title, 100.0, bytes_read, bytes_written, tot_in, tot_out, from_ram, lane_counts)
            finally:
                if fin is not None: fin.close()

            safe_replace(tmp_fn, fn)
        except Exception:
            if os.path.exists(tmp_fn):
                try: os.remove(tmp_fn)
                except Exception: pass
            raise
        finally:
            if cache_chunks is not None: cache_chunks.clear()
            if pre_scan is not None: pre_scan["cache"] = None; pre_scan["parsed_root"] = None

        new_sz = os.path.getsize(fn)
        update_exact_note_cache(fn, tot_out)
        return fn, src_sz, new_sz, tot_in, tot_out, max(0.0, (1.0 - (new_sz / max(1, src_sz))) * 100.0), time.perf_counter() - t_write, fmt

    def compute_global_allocation(scanned, global_target, strategy="waterfill", cut_small_if_needed=False):
        small_items = [x for x in scanned if x["is_small"]]
        big_items = [x for x in scanned if not x["is_small"]]
        targets = {}
        if sum(x["total_notes"] for x in scanned) <= global_target:
            for x in scanned: targets[x["fn"]] = x["total_notes"]
            return {"targets": targets, "n_big": len(big_items), "n_small": len(small_items), "small_notes": sum(x["total_notes"] for x in small_items), "base_div": global_target // max(1, len(big_items) if big_items else len(scanned)), "small_overflow": False}

        if not big_items or cut_small_if_needed:
            pool_items, small_notes, avail, small_overflow = list(scanned), 0, int(global_target), False
        else:
            small_notes = sum(x["total_notes"] for x in small_items)
            for x in small_items: targets[x["fn"]] = x["total_notes"]
            if small_notes >= global_target: avail, small_overflow, pool_items = 0, True, list(big_items)
            else: avail, small_overflow, pool_items = int(global_target - small_notes), False, list(big_items)

        if avail <= 0:
            for x in pool_items: targets[x["fn"]] = min(x["total_notes"], 1 if x["total_notes"] > 0 else 0)
        elif strategy == "weighted":
            sparse_sum, dense_sum = sum(x["sparse_notes"] for x in pool_items), sum(x["dense_notes"] for x in pool_items)
            if sparse_sum <= avail and dense_sum > 0:
                spam_pool, rem_extra = avail - sparse_sum, avail - sparse_sum
                for i, x in enumerate(pool_items):
                    add_sp = min(x["dense_notes"], rem_extra) if i == len(pool_items) - 1 else min(x["dense_notes"], int((spam_pool * x["dense_notes"]) / dense_sum))
                    targets[x["fn"]] = min(x["total_notes"], x["sparse_notes"] + add_sp); rem_extra -= add_sp
            else:
                tot_p, rem_a = max(1, sum(x["total_notes"] for x in pool_items)), avail
                for i, x in enumerate(pool_items):
                    q = min(x["total_notes"], rem_a) if i == len(pool_items) - 1 else min(x["total_notes"], int((avail * x["total_notes"]) / tot_p))
                    targets[x["fn"]] = q; rem_a -= q
        else:
            ordered = sorted(pool_items, key=lambda x: x["total_notes"])
            rem_budget, rem_cnt = avail, len(ordered)
            for idx_o, x in enumerate(ordered):
                share = rem_budget // rem_cnt
                if x["total_notes"] <= share:
                    targets[x["fn"]] = x["total_notes"]; rem_budget -= x["total_notes"]; rem_cnt -= 1
                else:
                    rem_slice = ordered[idx_o:]
                    base_q, extra = rem_budget // len(rem_slice), rem_budget % len(rem_slice)
                    for j, rx in enumerate(rem_slice):
                        targets[rx["fn"]] = min(rx["total_notes"], base_q + (1 if j >= len(rem_slice) - extra else 0))
                    break

        div_cnt = len(big_items) if big_items else max(1, len(scanned))
        return {"targets": targets, "n_big": len(big_items), "n_small": len(small_items), "small_notes": small_notes, "base_div": int(global_target // div_cnt), "small_overflow": small_overflow}

    def scan_queue_core(queue, ram_p, protect_finale, sus_mode, keep_cache=True, progress_hook=None):
        cache_left, scanned = (ram_p["cache_limit"] if keep_cache else 0), []
        for idx_q, fn in enumerate(queue, 1):
            bak_fn = fn + ".bak"
            src_fn = bak_fn if os.path.exists(bak_fn) else fn
            src_sz = os.path.getsize(src_fn)
            if progress_hook: progress_hook(idx_q, fn, src_sz, "...", 0.0, 0, False, scanned)
            fmt = detect_fnf_format(src_fn, ram_p["io_buf"])
            if progress_hook: progress_hook(idx_q, fn, src_sz, fmt, 5.0, 0, False, scanned)
            if fmt in ("v_slice", "codename", "flat_notes"):
                res = smart_scan_structured(src_fn, src_sz, fmt, ram_p, sus_mode, keep_root=(keep_cache and src_sz <= cache_left))
                if progress_hook: progress_hook(idx_q, fn, src_sz, fmt, 100.0, res["total_notes"], res["parsed_root"] is not None, scanned)
            else:
                res = smart_scan_section_notes(src_fn, src_sz, ram_p, protect_finale, sus_mode, cache_left,
                                               lambda pct, tot_n, in_ram: progress_hook(idx_q, fn, src_sz, fmt, pct, tot_n, in_ram, scanned) if progress_hook else None)
            update_exact_note_cache(src_fn, res["total_notes"])
            if res.get("cache_mem", 0) > 0: cache_left = max(0, cache_left - res["cache_mem"])
            res.update({"fn": fn, "src_fn": src_fn, "src_sz": src_sz, "fmt": fmt, "is_small": (src_sz < GLOBAL_EXEMPT_BYTES)})
            scanned.append(res)
            if progress_hook: progress_hook(idx_q, fn, src_sz, fmt, 100.0, res["total_notes"], res.get("cache") is not None, scanned)
        return scanned

    def get_preset_display(state):
        lang, p = state["lang"], PRESETS[state["p_idx"]]
        pid = p["id"]
        if p.get("global_pool"):
            gv = global_cfg["target_notes"]
            return f"{tr(lang, 'preset_2_n')} ({gv:,} {tr(lang, 'notes_w')}, {'waterfill' if global_cfg['strategy'] == 'waterfill' else 'weighted'})", p["badge"], tr(lang, "preset_2_d")
        if p.get("custom"):
            m, v = custom_cfg["mode"], custom_cfg["value"]
            if m == "target_notes": return f"{tr(lang, 'preset_8_s')}: <= {int(v):,} {tr(lang, 'notes_w')}", "EXACT CAP", tr(lang, "preset_8_d")
            if m == "target_pct": return f"{tr(lang, 'preset_8_s')}: {v:g}%", "CUSTOM %", tr(lang, "preset_8_d")
            if m == "nps": return f"{tr(lang, 'preset_8_s')}: ~{int(v):,} NPS", "CUSTOM NPS", tr(lang, "preset_8_d")
            return f"{tr(lang, 'preset_8_s')}: {v:g} ms", "CUSTOM MS", tr(lang, "preset_8_d")
        return tr(lang, f"preset_{pid}_n"), p["badge"], tr(lang, f"preset_{pid}_d")

    # =========================================================================
    #                 ИНТЕРФЕЙС #1: ОКНО GUI (60 FPS + БЕЛАЯ/СЕЗОННЫЕ ТЕМЫ)
    # =========================================================================

    def run_gui_studio(state, pc):
        _set_console_visible(False)
        try: ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception: pass

        root = tk.Tk()
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        win_w, win_h = min(1320, max(1000, sw - 60)), min(840, max(660, sh - 60))
        root.geometry(f"{win_w}x{win_h}+{(sw - win_w) // 2}+{(sh - win_h) // 2}")
        root.minsize(980, 640)
        root.title(f"OTFC {VERSION_TAG} — Optimize Tool For FNF Chart ({JSON_ENGINE})")

        nav_result = {"next": "quit"}
        gui_files = get_json_list()
        selected_set = set()
        cur_file = [gui_files[0][0] if gui_files else None]
        status_info = [tr(state["lang"], "ready_msg", v=VERSION_TAG, je=JSON_ENGINE, mb=anim.alloc_mb), "info"]

        job_lock = threading.Lock()
        job = {
            "running": False, "kind": "", "phase_num": 0, "phase_title": "IDLE",
            "phase_pct": 0.0, "bytes_read": 0, "bytes_written": 0, "tot_in": 0, "tot_out": 0,
            "cur_idx": 1, "total_cnt": 1, "fn": "", "src_sz": 0, "target_cap": None,
            "lane_counts": [0, 0, 0, 0], "batch_t0": 0.0, "phase_t0": 0.0,
            "spd_hist": [], "done_payload": None, "error": None,
        }
        anim_vars = {"tick": 0, "disp_pct": 0.0, "disp_lanes": [0.0, 0.0, 0.0, 0.0], "last_note_est": 0, "last_exact": False}
        bot.push(tr(state["lang"], "bot_hello", v=VERSION_TAG, je=JSON_ENGINE), "cyan")

        # Фоновый замер GPU/Диска, чтобы окно GUI открывалось МГНОВЕННО (< 0.1с)
        def _bg_hw():
            try:
                pc["gpu"] = detect_gpu()
                pc["disk_spd"] = run_disk_benchmark()
            except Exception: pass
        if pc.get("lazy_scan"):
            pc["lazy_scan"] = False
            threading.Thread(target=_bg_hw, daemon=True).start()

        def C(): return THEMES[state["theme_idx"]]["hex"]
        def _set_status(msg, kind="info"): status_info[0], status_info[1] = msg, kind

        c = C()
        root.configure(bg=c["bg"])
        hdr_canvas = tk.Canvas(root, height=84, bg=c["card"], highlightthickness=1, highlightbackground=c["brd"]); hdr_canvas.pack(fill="x", padx=12, pady=(10, 6))
        preset_frame = tk.Frame(root, bg=c["card"], highlightbackground=c["brd"], highlightthickness=1); preset_frame.pack(fill="x", padx=12, pady=(0, 6))
        opts_frame = tk.Frame(root, bg=c["card"], highlightbackground=c["brd"], highlightthickness=1); opts_frame.pack(fill="x", padx=12, pady=(0, 6))

        mid_pane = tk.Frame(root, bg=c["bg"]); mid_pane.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        mid_pane.columnconfigure(0, weight=5, minsize=380); mid_pane.columnconfigure(1, weight=7, minsize=500); mid_pane.rowconfigure(0, weight=1)

        files_box = tk.Frame(mid_pane, bg=c["card"], highlightbackground=c["brd"], highlightthickness=1); files_box.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        files_hdr = tk.Frame(files_box, bg=c["card"]); files_hdr.pack(fill="x", padx=10, pady=(8, 4))
        lbl_files_title = tk.Label(files_hdr, text="", font=("Segoe UI", 10, "bold"), bg=c["card"], fg=c["pri"]); lbl_files_title.pack(side="left")
        lbl_files_stat = tk.Label(files_hdr, text="", font=("Consolas", 9), bg=c["card"], fg=c["mut"]); lbl_files_stat.pack(side="right")
        f_btn_row = tk.Frame(files_box, bg=c["card"]); f_btn_row.pack(fill="x", padx=10, pady=(0, 6))
        list_wrap = tk.Frame(files_box, bg=c["bg"]); list_wrap.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        file_sb = tk.Scrollbar(list_wrap, orient="vertical")
        file_lb = tk.Listbox(list_wrap, font=("Consolas", 10), bg=c["bg"], fg=c["txt"], selectbackground=c["card2"], selectforeground=c["pri"], activestyle="none", bd=0, highlightthickness=0, yscrollcommand=file_sb.set)
        file_sb.config(command=file_lb.yview); file_sb.pack(side="right", fill="y"); file_lb.pack(side="left", fill="both", expand=True)

        right_col = tk.Frame(mid_pane, bg=c["bg"]); right_col.grid(row=0, column=1, sticky="nsew")
        right_col.rowconfigure(0, weight=6, minsize=210); right_col.rowconfigure(1, weight=5, minsize=185); right_col.columnconfigure(0, weight=1)

        graph_box = tk.Frame(right_col, bg=c["card"], highlightbackground=c["brd"], highlightthickness=1); graph_box.grid(row=0, column=0, sticky="nsew", pady=(0, 8))
        graph_canvas = tk.Canvas(graph_box, bg=c["bg"], highlightthickness=0); graph_canvas.pack(fill="both", expand=True, padx=8, pady=8)

        bot_box = tk.Frame(right_col, bg=c["card"], highlightbackground=c["brd"], highlightthickness=1); bot_box.grid(row=1, column=0, sticky="nsew")
        bot_hdr_f = tk.Frame(bot_box, bg=c["card"]); bot_hdr_f.pack(fill="x", padx=10, pady=(6, 2))
        lbl_bot_title = tk.Label(bot_hdr_f, text="", font=("Segoe UI", 10, "bold"), bg=c["card"], fg=c["pri"]); lbl_bot_title.pack(side="left")
        lbl_bot_tag = tk.Label(bot_hdr_f, text="", font=("Consolas", 9, "bold"), bg=c["card"], fg=c["sec"]); lbl_bot_tag.pack(side="right")
        bot_text = tk.Text(bot_box, font=("Consolas", 9), bg=c["bg"], fg=c["txt"], wrap="word", bd=0, highlightthickness=0, padx=8, pady=4, state="disabled")
        bot_text.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        foot_frame = tk.Frame(root, bg=c["card"], highlightbackground=c["brd"], highlightthickness=1); foot_frame.pack(fill="x", padx=12, pady=(0, 10))
        lbl_status = tk.Label(foot_frame, text="", font=("Segoe UI", 9, "bold"), bg=c["card"], fg=c["grn"], anchor="w"); lbl_status.pack(fill="x", padx=12, pady=(6, 4))
        act_row = tk.Frame(foot_frame, bg=c["card"]); act_row.pack(fill="x", padx=10, pady=(0, 8))

        preset_btns = []
        p_top_row = tk.Frame(preset_frame, bg=c["card"]); p_top_row.pack(fill="x", padx=10, pady=(7, 3))
        lbl_preset_hdr = tk.Label(p_top_row, text="", font=("Segoe UI", 9, "bold"), bg=c["card"], fg=c["pri"]); lbl_preset_hdr.pack(side="left")
        lbl_preset_badge = tk.Label(p_top_row, text="", font=("Consolas", 9, "bold"), bg=c["card2"], fg=c["sec"], padx=8, pady=1); lbl_preset_badge.pack(side="right")
        p_btn_row = tk.Frame(preset_frame, bg=c["card"]); p_btn_row.pack(fill="x", padx=10, pady=(2, 3))
        lbl_preset_desc = tk.Label(preset_frame, text="", font=("Segoe UI", 9), bg=c["card"], fg=c["mut"], anchor="w"); lbl_preset_desc.pack(fill="x", padx=10, pady=(0, 6))

        opt_top = tk.Frame(opts_frame, bg=c["card"]); opt_top.pack(fill="x", padx=10, pady=7)
        lbl_ram_warn = tk.Label(opts_frame, text="", font=("Segoe UI", 9, "bold"), bg=c["card"], fg=c["red"])

        def mk_btn(parent, text, cmd, bg_k="card2", fg_k="txt", bold=False, padx=10, pady=4):
            return tk.Button(parent, text=text, command=cmd, font=("Segoe UI", 9, "bold" if bold else "normal"),
                             bg=C()[bg_k], fg=C()[fg_k], activebackground=C()["pri"], activeforeground=C()["btn_fg"],
                             relief="flat", bd=0, padx=padx, pady=pady, cursor="hand2")

        def _make_modal(title, mw=560, mh=360):
            col = C()
            win = tk.Toplevel(root); win.title(title); win.configure(bg=col["bg"]); win.transient(root); win.grab_set()
            rx, ry, rw, rh = root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height()
            win.geometry(f"{mw}x{mh}+{max(20, rx + (rw - mw) // 2)}+{max(20, ry + (rh - mh) // 2)}")
            return win, col

        def gui_theme_picker_dialog():
            col = C(); win, _ = _make_modal("Выбор темы оформления / Theme Picker", 480, 440)
            tk.Label(win, text="ВЫБЕРИТЕ ТЕМУ ОФОРМЛЕНИЯ", font=("Segoe UI", 12, "bold"), bg=col["bg"], fg=col["pri"]).pack(pady=(12, 8))
            for idx_t, th in enumerate(THEMES):
                hx = th["hex"]
                mark = "✓ " if idx_t == state["theme_idx"] else "   "
                b = tk.Button(win, text=f"{mark}{th['name']}", font=("Segoe UI", 10, "bold"),
                              bg=hx["card2"], fg=hx["txt"], activebackground=hx["pri"], activeforeground=hx["btn_fg"],
                              relief="flat", bd=1, highlightbackground=hx["pri"], pady=6, cursor="hand2",
                              command=lambda i=idx_t: (state.__setitem__("theme_idx", i), apply_theme(i), restyle_widgets(), refresh_ui_texts(), win.destroy()))
                b.pack(fill="x", padx=24, pady=3)
            mk_btn(win, "Close", win.destroy, padx=16, pady=5).pack(pady=8)
            win.wait_window()

        def gui_custom_dialog(start_max=False):
            col = C(); win, _ = _make_modal(tr(state["lang"], "preset_8_n"), 560, 390)
            tk.Label(win, text=tr(state["lang"], "preset_8_n"), font=("Segoe UI", 12, "bold"), bg=col["bg"], fg=col["pri"]).pack(pady=(14, 6))
            mode_var, val_var = tk.StringVar(value="target_notes" if start_max else custom_cfg["mode"]), tk.StringVar(value=str(custom_cfg["value"]))
            mf = tk.Frame(win, bg=col["card"], highlightbackground=col["brd"], highlightthickness=1); mf.pack(fill="x", padx=18, pady=8)
            for mv, ml in (("target_notes", "1. Точный лимит нот в файле (напр. 35k, 3.3m, 3.5m)"),
                           ("target_pct", "2. Процент нот от оригинала (напр. 50 = -50%)"),
                           ("nps", "3. Лимит нот В СЕКУНДУ / NPS (напр. 100, 3300)"),
                           ("ms", "4. Минимальный шаг на линию в мс (напр. 0.5, 15)")):
                tk.Radiobutton(mf, text=ml, variable=mode_var, value=mv, font=("Segoe UI", 10), bg=col["card"], fg=col["txt"], selectcolor=col["card2"]).pack(anchor="w", padx=12, pady=4)
            ef = tk.Frame(win, bg=col["bg"]); ef.pack(fill="x", padx=18, pady=10)
            tk.Label(ef, text="Value:", font=("Segoe UI", 10, "bold"), bg=col["bg"], fg=col["txt"]).pack(side="left")
            ent = tk.Entry(ef, textvariable=val_var, font=("Consolas", 12, "bold"), bg=col["card2"], fg=col["pri"], insertbackground=col["pri"], relief="flat")
            ent.pack(side="left", fill="x", expand=True, padx=(10, 0), ipady=5); ent.focus_set()
            qf = tk.Frame(win, bg=col["bg"]); qf.pack(fill="x", padx=18)
            for ql, qv in (("15K", "15k"), ("35K", "35k"), ("100K", "100k"), ("500K", "500k"), ("3.3M", "3.3m"), ("3.5M", "3.5m")):
                mk_btn(qf, ql, lambda v=qv: (mode_var.set("target_notes"), val_var.set(v)), padx=8, pady=3).pack(side="left", padx=3)
            res = {"ok": False}
            def _apply():
                m = mode_var.get()
                try:
                    v = parse_user_number(val_var.get(), allow_suffix=(m != "ms"))
                    if m == "target_notes":
                        vi = int(round(v))
                        if vi < 50: raise ValueError
                        custom_cfg.update({"mode": m, "value": vi, "configured": True})
                    elif m == "target_pct":
                        if not (1.0 <= v <= 99.9): raise ValueError
                        custom_cfg.update({"mode": m, "value": float(v), "configured": True})
                    elif m == "nps":
                        if v >= 10_000 and messagebox.askyesno("NPS vs Max Notes", f"Вы ввели {v:,.0f} нот В СЕКУНДУ!\nПереключить на лимит {int(round(v)):,} нот ВО ВСЁМ ФАЙЛЕ?", parent=win):
                            custom_cfg.update({"mode": "target_notes", "value": int(round(v)), "configured": True}); res["ok"] = True; win.destroy(); return
                        custom_cfg.update({"mode": m, "value": float(v), "configured": True})
                    else: custom_cfg.update({"mode": m, "value": float(v), "configured": True})
                    res["ok"] = True; win.destroy()
                except ValueError: messagebox.showerror("Error", "Введите корректное положительное число!", parent=win)
            bf = tk.Frame(win, bg=col["bg"]); bf.pack(fill="x", padx=18, pady=14)
            mk_btn(bf, "OK", _apply, bg_k="grn", fg_k="btn_fg", bold=True, padx=16, pady=6).pack(side="right", padx=4)
            mk_btn(bf, "Cancel", win.destroy, padx=14, pady=6).pack(side="right", padx=4)
            win.bind("<Return>", lambda e: _apply()); win.wait_window()
            if res["ok"]: state["p_idx"] = 7; _set_status(get_preset_display(state)[0], "ok"); refresh_ui_texts()

        def gui_global_pool_dialog():
            col = C(); win, _ = _make_modal(tr(state["lang"], "preset_2_n"), 540, 320)
            tk.Label(win, text=tr(state["lang"], "preset_2_n"), font=("Segoe UI", 12, "bold"), bg=col["bg"], fg=col["pri"]).pack(pady=(14, 6))
            tk.Label(win, text=tr(state["lang"], "preset_2_d"), font=("Segoe UI", 9), bg=col["bg"], fg=col["mut"], wraplength=490).pack(pady=(0, 8))
            val_var = tk.StringVar(value=str(global_cfg["target_notes"]))
            ef = tk.Frame(win, bg=col["bg"]); ef.pack(fill="x", padx=18, pady=8)
            tk.Label(ef, text="Total Notes:", font=("Segoe UI", 10, "bold"), bg=col["bg"], fg=col["txt"]).pack(side="left")
            ent = tk.Entry(ef, textvariable=val_var, font=("Consolas", 12, "bold"), bg=col["card2"], fg=col["pri"], insertbackground=col["pri"], relief="flat")
            ent.pack(side="left", fill="x", expand=True, padx=(10, 0), ipady=5); ent.focus_set()
            qf = tk.Frame(win, bg=col["bg"]); qf.pack(fill="x", padx=18, pady=4)
            for ql, qv in (("5M", "5m"), ("10M", "10m"), ("15M", "15m"), ("17M", "17m"), ("25M", "25m")):
                mk_btn(qf, ql, lambda v=qv: val_var.set(v), padx=10, pady=4).pack(side="left", padx=4)
            strat_var = tk.StringVar(value=global_cfg["strategy"])
            sf = tk.Frame(win, bg=col["card"], highlightbackground=col["brd"], highlightthickness=1); sf.pack(fill="x", padx=18, pady=8)
            tk.Radiobutton(sf, text="Waterfill (Лимит / >=10МБ + умный перелив остатка)", variable=strat_var, value="waterfill", bg=col["card"], fg=col["txt"], selectcolor=col["card2"]).pack(anchor="w", padx=10, pady=3)
            tk.Radiobutton(sf, text="Weighted (Защита редких >=12мс + доля по спаму)", variable=strat_var, value="weighted", bg=col["card"], fg=col["txt"], selectcolor=col["card2"]).pack(anchor="w", padx=10, pady=3)
            res = {"ok": False}
            def _apply():
                try:
                    vi = int(round(parse_user_number(val_var.get(), allow_suffix=True)))
                    if vi < 100: raise ValueError
                    global_cfg.update({"target_notes": vi, "strategy": strat_var.get(), "configured": True}); res["ok"] = True; win.destroy()
                except ValueError: messagebox.showerror("Error", "Введите корректное число (напр. 15m, 17m).", parent=win)
            bf = tk.Frame(win, bg=col["bg"]); bf.pack(fill="x", padx=18, pady=10)
            mk_btn(bf, "OK", _apply, bg_k="grn", fg_k="btn_fg", bold=True, padx=16, pady=6).pack(side="right", padx=4)
            mk_btn(bf, "Cancel", win.destroy, padx=14, pady=6).pack(side="right", padx=4)
            win.bind("<Return>", lambda e: _apply()); win.wait_window()
            if res["ok"]: state["p_idx"] = 1; _set_status(get_preset_display(state)[0], "ok"); refresh_ui_texts()

        def gui_ram_dialog():
            col = C(); win, _ = _make_modal("RAM Allocation", 500, 270)
            tot_r, av_r, ld = get_ram_stats()
            tk.Label(win, text="RAM BUFFER LIMIT (MB / GB)", font=("Segoe UI", 12, "bold"), bg=col["bg"], fg=col["pri"]).pack(pady=(14, 4))
            tk.Label(win, text=f"Free RAM: {av_r:.1f} / {tot_r:.1f} GB ({ld}% used)  •  Anim pool: {anim.alloc_mb} MB", font=("Consolas", 9), bg=col["bg"], fg=col["grn"]).pack(pady=(0, 8))
            rv = tk.StringVar(value=str(get_active_ram_mb(state["d_idx"])))
            ent = tk.Entry(win, textvariable=rv, font=("Consolas", 12, "bold"), bg=col["card2"], fg=col["pri"], relief="flat"); ent.pack(fill="x", padx=24, ipady=5); ent.focus_set()
            qf = tk.Frame(win, bg=col["bg"]); qf.pack(fill="x", padx=24, pady=8)
            for ql, qv in (("256", "256"), ("350 Safe", "350"), ("450", "450"), ("700", "700"), ("1024", "1024"), ("1536", "1536")):
                mk_btn(qf, ql, lambda v=qv: rv.set(v), padx=6, pady=3).pack(side="left", padx=2)
            def _apply():
                try:
                    mb = max(96, int(round(parse_user_number(rv.get(), allow_suffix=True, default_unit_g=True))))
                    risk = evaluate_ram_risk(mb, pc)
                    if risk and not messagebox.askyesno(risk["title"], "\n".join(risk["lines"]) + f"\n\nKeep {mb} MB?", parent=win): return
                    ram_custom_mb[0] = mb; state["d_idx"] = len(RAM_PROFILES) - 1; win.destroy(); refresh_ui_texts()
                except ValueError: messagebox.showerror("Error", "Invalid number (700, 1024, 1.5g)", parent=win)
            bf = tk.Frame(win, bg=col["bg"]); bf.pack(fill="x", padx=24, pady=10)
            mk_btn(bf, "Apply", _apply, bg_k="grn", fg_k="btn_fg", bold=True, padx=16, pady=6).pack(side="right", padx=4)
            mk_btn(bf, "Cancel", win.destroy, padx=14, pady=6).pack(side="right", padx=4)
            win.bind("<Return>", lambda e: _apply()); win.wait_window()

        def gui_bak_dialog():
            baks = [(fn, fn + ".bak") for fn, _ in gui_files if os.path.exists(fn + ".bak")]
            if not baks: messagebox.showinfo(".bak Manager", "Резервных копий (.bak) не найдено.", parent=root); return
            col = C(); win, _ = _make_modal(".bak Manager", 520, 290)
            tot_sz = sum(os.path.getsize(bp) for _, bp in baks if os.path.exists(bp))
            tk.Label(win, text=f".BAK MANAGER ({len(baks)} files, {fmt_size(tot_sz)})", font=("Segoe UI", 12, "bold"), bg=col["bg"], fg=col["pri"]).pack(pady=(14, 6))
            cfn = cur_file[0]; has_cur = bool(cfn and os.path.exists(cfn + ".bak"))
            def _do(is_res, all_f):
                tlist = baks if all_f else [(cfn, cfn + ".bak")]
                done = 0
                for dst, bp in tlist:
                    try:
                        if is_res: trf = dst + ".restore.tmp"; shutil.copy2(bp, trf); safe_replace(trf, dst)
                        else: os.remove(bp)
                        done += 1
                    except Exception: pass
                win.destroy(); refresh_files(); _set_status(f"{'Restored' if is_res else 'Deleted .bak'}: {done}", "ok")
            if has_cur:
                mk_btn(win, f"Restore ONLY: {cfn}", lambda: _do(True, False), bg_k="grn", fg_k="btn_fg", bold=True).pack(fill="x", padx=24, pady=4)
                mk_btn(win, f"Delete .bak ONLY: {cfn}", lambda: _do(False, False), bg_k="ylw", fg_k="btn_fg", bold=True).pack(fill="x", padx=24, pady=4)
            mk_btn(win, f"Restore ALL ({len(baks)})", lambda: _do(True, True), bg_k="pri", fg_k="btn_fg", bold=True).pack(fill="x", padx=24, pady=4)
            mk_btn(win, f"Delete ALL .bak ({len(baks)})", lambda: _do(False, True), bg_k="red", fg_k="btn_fg", bold=True).pack(fill="x", padx=24, pady=4)
            mk_btn(win, "Close", win.destroy).pack(pady=10); win.wait_window()

        def gui_global_plan_modal(scanned):
            col = C(); win, _ = _make_modal("SMART GLOBAL POOL PLAN", 780, 520)
            res, cut_small, strat_var = {"targets": None}, tk.BooleanVar(value=False), tk.StringVar(value=global_cfg["strategy"])
            lbl_info = tk.Label(win, text="", font=("Consolas", 10, "bold"), bg=col["bg"], fg=col["pri"], justify="left"); lbl_info.pack(fill="x", padx=16, pady=(12, 6))
            txt = tk.Text(win, font=("Consolas", 9), bg=col["card"], fg=col["txt"], bd=0, highlightthickness=1, highlightbackground=col["brd"], padx=10, pady=8); txt.pack(fill="both", expand=True, padx=16, pady=6)
            def _recalc():
                global_cfg["strategy"] = strat_var.get()
                plan = compute_global_allocation(scanned, global_cfg["target_notes"], global_cfg["strategy"], cut_small_if_needed=cut_small.get())
                tgts = plan["targets"]; t_orig, t_plan = sum(x["total_notes"] for x in scanned), sum(tgts[x["fn"]] for x in scanned)
                lbl_info.config(text=f"Goal: {global_cfg['target_notes']:,}  |  >=10MB: {plan['n_big']} (base {plan['base_div']:,})  |  <10MB: {plan['n_small']} ({plan['small_notes']:,})\nTotal: {t_orig:,} -> {t_plan:,} notes  (Cut: {max(0, t_orig - t_plan):,})")
                txt.config(state="normal"); txt.delete("1.0", "end")
                for it in scanned:
                    fn, on, tn = it["fn"], it["total_notes"], tgts[it["fn"]]
                    pct = max(0.0, (1.0 - (tn / max(1, on))) * 100.0) if on > 0 else 0.0
                    txt.insert("end", f"[{'<10MB' if it['is_small'] else '>=10MB':<6}] {fn:<30} {fmt_size(it['src_sz']):>9} | {on:>10,} (sp:{it['sparse_notes']:,}) -> {tn:>10,} (-{pct:4.1f}%)\n")
                txt.config(state="disabled"); return tgts
            cur_tgts = [_recalc()]
            ctrl = tk.Frame(win, bg=col["bg"]); ctrl.pack(fill="x", padx=16, pady=10)
            tk.Radiobutton(ctrl, text="Waterfill", variable=strat_var, value="waterfill", command=lambda: cur_tgts.__setitem__(0, _recalc()), bg=col["bg"], fg=col["txt"], selectcolor=col["card2"]).pack(side="left", padx=4)
            tk.Radiobutton(ctrl, text="Weighted", variable=strat_var, value="weighted", command=lambda: cur_tgts.__setitem__(0, _recalc()), bg=col["bg"], fg=col["txt"], selectcolor=col["card2"]).pack(side="left", padx=4)
            tk.Checkbutton(ctrl, text="Cut <10MB too", variable=cut_small, command=lambda: cur_tgts.__setitem__(0, _recalc()), bg=col["bg"], fg=col["ylw"], selectcolor=col["card2"]).pack(side="left", padx=8)
            mk_btn(ctrl, "▶ LAUNCH PLAN", lambda: (res.__setitem__("targets", cur_tgts[0]), win.destroy()), bg_k="grn", fg_k="btn_fg", bold=True, padx=14, pady=6).pack(side="right", padx=4)
            mk_btn(ctrl, "Cancel", win.destroy, padx=12, pady=6).pack(side="right", padx=4)
            win.wait_window(); return res["targets"]

        def gui_show_inspector_modal(fn, info):
            col = C(); win, _ = _make_modal(f"Inspector • {fn}", 760, 520)
            dur, tot_n, sc = info["duration_sec"], info["total_notes"], info["sec_counts"]
            pk_sec, pk_nps = max(sc.items(), key=lambda x: x[1]) if sc else (0, 0)
            tk.Label(win, text=f"{fn}  •  {tot_n:,} {tr(state['lang'], 'notes_w')}  (Sparse: {info['sparse_notes']:,} | Spam: {info['dense_notes']:,})", font=("Segoe UI", 11, "bold"), bg=col["bg"], fg=col["pri"]).pack(pady=(12, 4))
            tk.Label(win, text=f"Len: {fmt_time(dur)}  |  Avg: {info['avg_nps']:,.1f} NPS  |  Peak: {pk_nps:,} NPS (@ {fmt_time(pk_sec)})  |  Sustains: <50ms={info['sus_micro']:,} >=150ms={info['sus_long']:,}", font=("Consolas", 9), bg=col["bg"], fg=col["txt"]).pack(pady=(0, 8))
            cv = tk.Canvas(win, height=230, bg=col["card"], highlightbackground=col["brd"], highlightthickness=1); cv.pack(fill="both", expand=True, padx=16, pady=6)
            win.update_idletasks()
            cw, ch = max(400, cv.winfo_width()), max(180, cv.winfo_height())
            bins, heat = 64, [0] * 64
            if sc and info["max_tm"] is not None and info["min_tm"] is not None:
                s0, s1 = int(info["min_tm"] // 1000.0), int(info["max_tm"] // 1000.0); span = max(1, s1 - s0 + 1)
                for k, v in sc.items():
                    bi = min(bins - 1, max(0, int(((k - s0) * bins) / span)))
                    if v > heat[bi]: heat[bi] = v
            hmx = max(1, max(heat)); pad_l, pad_b, gw, gh = 20, 26, cw - 40, ch - 44; bw_x = gw / bins; pts = []
            for i, hv in enumerate(heat):
                r = hv / hmx; x0 = pad_l + i * bw_x; y0 = pad_b + gh * (1.0 - r)
                b_col = col["red"] if r >= 0.78 else (col["sec"] if r >= 0.5 else (col["ylw"] if r >= 0.25 else col["pri"]))
                cv.create_rectangle(x0, y0, x0 + max(2, bw_x - 2), pad_b + gh, fill=b_col, outline=""); pts.extend((x0 + bw_x * 0.5, y0))
            if len(pts) >= 4: cv.create_line(*pts, fill=col["txt"], width=2, smooth=True)
            cv.create_text(pad_l, 12, text="TRACK DENSITY HEATMAP", anchor="w", fill=col["pri"], font=("Segoe UI", 9, "bold"))
            lf = tk.Frame(win, bg=col["card"], highlightbackground=col["brd"], highlightthickness=1); lf.pack(fill="x", padx=16, pady=6)
            lc = info["lane_counts"]
            tk.Label(lf, text=f"← LEFT: {lc[0]:,}    ↓ DOWN: {lc[1]:,}    ↑ UP: {lc[2]:,}    → RIGHT: {lc[3]:,}", font=("Consolas", 10, "bold"), bg=col["card"], fg=col["grn"]).pack(pady=8)
            mk_btn(win, "Close", win.destroy, padx=18, pady=6).pack(pady=(4, 12)); win.wait_window()

        def gui_show_summary_modal(logs, elapsed):
            col = C(); win, _ = _make_modal(tr(state["lang"], "summary_title"), 680, 440)
            toz, tnz, tni, tno = sum(x[1] for x in logs), sum(x[2] for x in logs), sum(x[3] for x in logs), sum(x[4] for x in logs)
            rat = max(0.0, (1.0 - (tnz / max(1, toz))) * 100.0) if toz > 0 else 0.0
            tk.Label(win, text=f"{tr(state['lang'], 'summary_card')} {VERSION_TAG} ({JSON_ENGINE})", font=("Segoe UI", 13, "bold"), bg=col["bg"], fg=col["grn"]).pack(pady=(12, 4))
            tk.Label(win, text=f"{tr(state['lang'], 'files_cnt')}: {len(logs)}  |  {fmt_size(toz)} -> {fmt_size(tnz)} (-{rat:.1f}%)  |  {tni:,} -> {tno:,} {tr(state['lang'], 'notes_w')}  |  {fmt_time(elapsed)}", font=("Consolas", 10, "bold"), bg=col["bg"], fg=col["txt"]).pack(pady=(0, 8))
            txt = tk.Text(win, font=("Consolas", 9), bg=col["card"], fg=col["txt"], bd=0, highlightthickness=1, highlightbackground=col["brd"], padx=10, pady=8); txt.pack(fill="both", expand=True, padx=16, pady=6)
            for c_fn, _, _, c_ni, c_no, c_rat, c_sec, c_fmt in logs:
                txt.insert("end", f"✓ {c_fn:<26} [{c_fmt:<7}]  {c_ni:>9,} -> {c_no:>9,}  (-{c_rat:4.1f}%)  {fmt_time(c_sec)}\n")
            if tni == 0: txt.insert("end", f"\n{tr(state['lang'], 'zero_notes')}\n")
            elif tni == tno: txt.insert("end", f"\n{tr(state['lang'], 'zero_cut')}\n")
            txt.config(state="disabled")
            mk_btn(win, "OK", win.destroy, bg_k="grn", fg_k="btn_fg", bold=True, padx=22, pady=6).pack(pady=10); win.wait_window()

        def gui_show_scan_modal(scanned):
            col = C(); win, _ = _make_modal(f"Folder Scan ({len(scanned)})", 760, 480)
            tk.Label(win, text=f"SCAN COMPLETE: {len(scanned)} files  •  {sum(x['total_notes'] for x in scanned):,} {tr(state['lang'], 'notes_w')}", font=("Segoe UI", 12, "bold"), bg=col["bg"], fg=col["pri"]).pack(pady=(12, 6))
            txt = tk.Text(win, font=("Consolas", 9), bg=col["card"], fg=col["txt"], bd=0, highlightthickness=1, highlightbackground=col["brd"], padx=10, pady=8); txt.pack(fill="both", expand=True, padx=16, pady=6)
            for it in scanned:
                r = "CRASH RISK" if (it["total_notes"] > 3_300_000 or it["peak_nps"] >= 15000) else ("HEAVY" if it["total_notes"] > 500_000 else "OK")
                txt.insert("end", f"[{r:<10}] [{'<10MB' if it['is_small'] else '>=10MB':<6}] {it['fn']:<26} {fmt_size(it['src_sz']):>9} | {it['total_notes']:>10,} (sp:{it['sparse_notes']:,}) | Peak: {it['peak_nps']:,} NPS\n")
            txt.config(state="disabled")
            mk_btn(win, "Close", win.destroy, padx=20, pady=6).pack(pady=10); win.wait_window()

        def refresh_files():
            nonlocal gui_files
            gui_files = get_json_list(); file_lb.delete(0, "end")
            for fn, sz in gui_files:
                ign = state["ignore_event"] and is_event_file(fn)
                mark = "[IGN]" if ign else ("[✓]  " if fn in selected_set else "[ ]  ")
                bak_t = " [.bak]" if os.path.exists(fn + ".bak") else ""
                sz_t = " <10M" if (PRESETS[state["p_idx"]].get("global_pool") and sz < GLOBAL_EXEMPT_BYTES) else ""
                file_lb.insert("end", f" {mark} {fn:<30} {fmt_size(sz):>9}{bak_t}{sz_t}")
            if gui_files:
                if cur_file[0] not in [x[0] for x in gui_files]: cur_file[0] = gui_files[0][0]
                file_lb.selection_set([x[0] for x in gui_files].index(cur_file[0]))
            else: cur_file[0] = None
            vs = [f for f in selected_set if not (state["ignore_event"] and is_event_file(f))]
            lbl_files_stat.config(text=f"{tr(state['lang'], 'selected')}: {len(vs)} ({fmt_size(sum(sz for fn, sz in gui_files if fn in vs))}) | {len(gui_files)}")

        def on_file_click(evt=None):
            sel = file_lb.curselection()
            if not sel: return
            fn, sz = gui_files[sel[0]]; cur_file[0] = fn; _set_status(f"{fn} ({fmt_size(sz)})", "info")

        def on_file_double_click(evt=None):
            sel = file_lb.curselection()
            if not sel: return
            fn, _ = gui_files[sel[0]]; cur_file[0] = fn
            if state["ignore_event"] and is_event_file(fn): _set_status(f"{fn} ignored [E]", "warn"); return
            if fn in selected_set: selected_set.remove(fn)
            else: selected_set.add(fn)
            refresh_files()

        file_lb.bind("<<ListboxSelect>>", on_file_click)
        file_lb.bind("<Double-Button-1>", on_file_double_click)
        file_lb.bind("<space>", lambda e: on_file_double_click())

        def select_preset(idx_p):
            state["p_idx"] = idx_p
            if idx_p == 1 and not global_cfg["configured"]: gui_global_pool_dialog()
            elif idx_p == 7 and not custom_cfg["configured"]: gui_custom_dialog()
            pn = get_preset_display(state)[0]; bot.push(pn, "cyan"); _set_status(pn, "ok"); refresh_ui_texts()

        def toggle_flag(key):
            state[key] = not state[key]
            if key == "ignore_event" and state[key]: selected_set.difference_update({f for f in selected_set if is_event_file(f)})
            refresh_files(); refresh_ui_texts(); bot.push(f"{key}: {'ON' if state[key] else 'OFF'}", "cyan")

        def cycle_sus(): state["sus_mode"] = (state["sus_mode"] + 1) % 3; refresh_ui_texts()
        def cycle_ram(): state["d_idx"] = (state["d_idx"] + 1) % len(RAM_PROFILES); refresh_ui_texts()
        def cycle_lang(): state["lang"] = LANG_ORDER[(LANG_ORDER.index(state["lang"]) + 1) % len(LANG_ORDER)]; bot.push(tr(state["lang"], "bot_lang"), "cyan"); refresh_ui_texts()

        def save_preset_gui():
            try: save_folder_preset(state); msg = f"{PRESET_FILENAME} ({tr(state['lang'], 'saved')})"; bot.push(msg, "green"); _set_status(msg, "ok")
            except Exception as exc: _set_status(str(exc), "err")

        def switch_to_cmd():
            with job_lock:
                if job["running"]: return
            state["ui_mode"] = "cmd"; nav_result["next"] = "switch_cmd"; root.destroy()

        def start_optimize():
            with job_lock:
                if job["running"]: return
            queue = [fn for fn, _ in gui_files if fn in selected_set and not (state["ignore_event"] and is_event_file(fn))]
            if not queue and cur_file[0]:
                if state["ignore_event"] and is_event_file(cur_file[0]): _set_status(f"{cur_file[0]} ignored!", "warn"); return
                queue = [cur_file[0]]
            if not queue: _set_status(tr(state["lang"], "no_json"), "warn"); return

            ram_mb = get_active_ram_mb(state["d_idx"])
            risk = evaluate_ram_risk(ram_mb, pc)
            if risk and not messagebox.askyesno(risk["title"], "\n".join(risk["lines"]) + f"\n\nRun with {ram_mb} MB?", parent=root): return

            ram_p, preset, lang = get_ram_budget_params(ram_mb), PRESETS[state["p_idx"]], state["lang"]

            def _run_worker(tgt_map=None, pre_map=None):
                logs, bt0 = [], time.perf_counter()
                try:
                    for qi, qfn in enumerate(queue, 1):
                        with job_lock: job.update({"cur_idx": qi, "total_cnt": len(queue), "fn": qfn, "phase_pct": 0.0, "phase_t0": time.perf_counter(), "spd_hist": []})
                        def _hook(d):
                            with job_lock:
                                job.update(d); dt = max(0.01, time.perf_counter() - (d.get("phase_t0") or job["phase_t0"]))
                                if d.get("bytes_read", 0) > 0:
                                    job["spd_hist"].append((d["bytes_read"] / (1024 * 1024)) / dt)
                                    if len(job["spd_hist"]) > 48: del job["spd_hist"][0]
                        logs.append(run_core_compression(qfn, preset, ram_p, state["bak"], state["protect_finale"], state["adaptive_spam"], state["sus_mode"], lang, exact_target_override=(tgt_map[qfn] if tgt_map else None), pre_scan=(pre_map.get(qfn) if pre_map else None), progress_hook=_hook))
                    with job_lock: job.update({"running": False, "done_payload": ("opt", logs, time.perf_counter() - bt0)})
                except Exception:
                    with job_lock: job.update({"running": False, "error": traceback.format_exc()})

            if preset.get("global_pool"):
                with job_lock: job.update({"running": True, "kind": "scan_pool", "batch_t0": time.perf_counter(), "phase_t0": time.perf_counter(), "phase_num": 1, "phase_title": "PRE-SCAN GLOBAL POOL", "phase_pct": 0.0, "spd_hist": [], "done_payload": None, "error": None})
                def _pool_scan():
                    try:
                        sc = scan_queue_core(queue, ram_p, state["protect_finale"], state["sus_mode"], keep_cache=True,
                                             progress_hook=lambda iq, sfn, ssz, fmt, pct, tn, ir, sc_l: job.update({"cur_idx": iq, "total_cnt": len(queue), "fn": sfn, "src_sz": ssz, "phase_pct": pct, "tot_in": tn, "tot_out": 0, "phase_title": f"SCAN [{fmt}]"}))
                        with job_lock: job.update({"running": False, "done_payload": ("pool_ready", sc, queue, ram_p)})
                    except Exception:
                        with job_lock: job.update({"running": False, "error": traceback.format_exc()})
                threading.Thread(target=_pool_scan, daemon=True).start()
            else:
                with job_lock: job.update({"running": True, "kind": "opt", "batch_t0": time.perf_counter(), "phase_t0": time.perf_counter(), "phase_num": 1, "phase_title": "STARTING...", "phase_pct": 0.0, "spd_hist": [], "done_payload": None, "error": None})
                threading.Thread(target=_run_worker, daemon=True).start()

        def start_inspect():
            with job_lock:
                if job["running"]: return
            fn = cur_file[0]
            if not fn: return
            ram_p = get_ram_budget_params(get_active_ram_mb(state["d_idx"]))
            with job_lock: job.update({"running": True, "kind": "inspect", "fn": fn, "src_sz": os.path.getsize(fn), "phase_num": 1, "phase_title": "INSPECTING...", "phase_pct": 0.0, "tot_in": 0, "tot_out": 0, "batch_t0": time.perf_counter(), "phase_t0": time.perf_counter(), "spd_hist": [], "done_payload": None, "error": None})
            def _insp_w():
                try:
                    sz = os.path.getsize(fn); fmt = detect_fnf_format(fn, ram_p["io_buf"])
                    info = smart_scan_structured(fn, sz, fmt, ram_p, 0, keep_root=False) if fmt in ("v_slice", "codename", "flat_notes") else smart_scan_section_notes(fn, sz, ram_p, False, 0, 0, lambda p, tn, _: job.update({"phase_pct": p, "tot_in": tn}), force_full_parse=True)
                    update_exact_note_cache(fn, info["total_notes"])
                    with job_lock: job.update({"running": False, "done_payload": ("inspect", fn, info)})
                except Exception:
                    with job_lock: job.update({"running": False, "error": traceback.format_exc()})
            threading.Thread(target=_insp_w, daemon=True).start()

        def start_folder_scan():
            with job_lock:
                if job["running"]: return
            q_scan = [fn for fn, _ in gui_files if (fn in selected_set or not selected_set) and not (state["ignore_event"] and is_event_file(fn))]
            if not q_scan: return
            ram_p = get_ram_budget_params(get_active_ram_mb(state["d_idx"]))
            with job_lock: job.update({"running": True, "kind": "scan_only", "batch_t0": time.perf_counter(), "phase_t0": time.perf_counter(), "phase_num": 1, "phase_title": "FOLDER SCAN", "phase_pct": 0.0, "spd_hist": [], "done_payload": None, "error": None})
            def _fs_w():
                try:
                    sc = scan_queue_core(q_scan, ram_p, state["protect_finale"], state["sus_mode"], keep_cache=False,
                                         progress_hook=lambda iq, sfn, ssz, fmt, pct, tn, ir, sc_l: job.update({"cur_idx": iq, "total_cnt": len(q_scan), "fn": sfn, "src_sz": ssz, "phase_pct": pct, "tot_in": tn, "phase_title": f"SCAN [{fmt}]"}))
                    with job_lock: job.update({"running": False, "done_payload": ("scan_only", sc)})
                except Exception:
                    with job_lock: job.update({"running": False, "error": traceback.format_exc()})
            threading.Thread(target=_fs_w, daemon=True).start()

        for idx_p in range(len(PRESETS)):
            b = mk_btn(p_btn_row, "", lambda i=idx_p: select_preset(i), padx=8, pady=4)
            b.pack(side="left", expand=True, fill="x", padx=2); preset_btns.append(b)

        btn_anti = mk_btn(opt_top, "", lambda: toggle_flag("adaptive_spam"), padx=8)
        btn_fin = mk_btn(opt_top, "", lambda: toggle_flag("protect_finale"), padx=8)
        btn_sus = mk_btn(opt_top, "", cycle_sus, padx=8)
        btn_ign = mk_btn(opt_top, "", lambda: toggle_flag("ignore_event"), padx=8)
        btn_bak = mk_btn(opt_top, "", lambda: toggle_flag("bak"), padx=8)
        btn_ram = mk_btn(opt_top, "", cycle_ram, padx=8)
        btn_ram_c = mk_btn(opt_top, "[O]", gui_ram_dialog, padx=6)
        btn_thm = mk_btn(opt_top, "", gui_theme_picker_dialog, padx=8)
        btn_lng = mk_btn(opt_top, "", cycle_lang, padx=8)
        for wb in (btn_anti, btn_fin, btn_sus, btn_ign, btn_bak, btn_ram, btn_ram_c, btn_thm, btn_lng): wb.pack(side="left", padx=2)

        btn_f_all = mk_btn(f_btn_row, "", lambda: (selected_set.clear() if (gui_files and all(f in selected_set for f, _ in gui_files if not (state["ignore_event"] and is_event_file(f)))) else selected_set.update(f for f, _ in gui_files if not (state["ignore_event"] and is_event_file(f))), refresh_files()), padx=7, pady=3)
        btn_f_noev = mk_btn(f_btn_row, "", lambda: (selected_set.clear(), selected_set.update(f for f, _ in gui_files if not is_event_file(f)), refresh_files()), padx=7, pady=3)
        btn_f_ref = mk_btn(f_btn_row, "↻", refresh_files, padx=7, pady=3)
        for wb in (btn_f_all, btn_f_noev, btn_f_ref): wb.pack(side="left", padx=2)

        btn_run = mk_btn(act_row, "", start_optimize, bg_k="grn", fg_k="btn_fg", bold=True, padx=16, pady=7)
        btn_insp = mk_btn(act_row, "", start_inspect, padx=11, pady=7)
        btn_scan = mk_btn(act_row, "", start_folder_scan, padx=11, pady=7)
        btn_pool = mk_btn(act_row, "[D] Pool", gui_global_pool_dialog, padx=10, pady=7)
        btn_cust = mk_btn(act_row, "[C] Custom", lambda: gui_custom_dialog(False), padx=10, pady=7)
        btn_bak_m = mk_btn(act_row, "", gui_bak_dialog, padx=10, pady=7)
        btn_save = mk_btn(act_row, "", save_preset_gui, padx=10, pady=7)
        btn_cmd = mk_btn(act_row, "", switch_to_cmd, bg_k="acc", fg_k="btn_fg", bold=True, padx=11, pady=7)
        btn_run.pack(side="left", padx=3)
        for wb in (btn_insp, btn_scan, btn_pool, btn_cust, btn_bak_m, btn_save): wb.pack(side="left", padx=2)
        btn_cmd.pack(side="right", padx=3)

        def restyle_widgets():
            col = C()
            root.configure(bg=col["bg"]); hdr_canvas.configure(bg=col["card"], highlightbackground=col["brd"])
            for fr in (preset_frame, opts_frame, files_box, graph_box, bot_box, foot_frame, files_hdr, f_btn_row, bot_hdr_f, p_top_row, p_btn_row, opt_top, act_row): fr.configure(bg=col["card"])
            for fr in (mid_pane, right_col, list_wrap): fr.configure(bg=col["bg"])
            for fr in (preset_frame, opts_frame, files_box, graph_box, bot_box, foot_frame): fr.configure(highlightbackground=col["brd"])
            file_lb.configure(bg=col["bg"], fg=col["txt"], selectbackground=col["card2"], selectforeground=col["pri"])
            graph_canvas.configure(bg=col["bg"]); bot_text.configure(bg=col["bg"], fg=col["txt"])
            lbl_files_title.configure(bg=col["card"], fg=col["pri"]); lbl_files_stat.configure(bg=col["card"], fg=col["mut"])
            lbl_bot_title.configure(bg=col["card"], fg=col["pri"]); lbl_bot_tag.configure(bg=col["card"], fg=col["sec"])
            lbl_preset_hdr.configure(bg=col["card"], fg=col["pri"]); lbl_preset_badge.configure(bg=col["card2"], fg=col["sec"])
            lbl_preset_desc.configure(bg=col["card"], fg=col["mut"]); lbl_status.configure(bg=col["card"]); lbl_ram_warn.configure(bg=col["card"], fg=col["red"])
            for wb in (btn_insp, btn_scan, btn_pool, btn_cust, btn_bak_m, btn_save, btn_f_all, btn_f_noev, btn_f_ref, btn_ram_c, btn_thm, btn_lng, btn_sus, btn_ram):
                wb.configure(bg=col["card2"], fg=col["txt"], activebackground=col["pri"], activeforeground=col["btn_fg"])
            btn_cmd.configure(bg=col["acc"], fg=col["btn_fg"])
            last_rendered_bot[0] = -1

        def refresh_ui_texts():
            col, lang = C(), state["lang"]
            lbl_preset_hdr.config(text=tr(lang, "mode_hdr"))
            pn, pbadge, pdesc = get_preset_display(state)
            lbl_preset_badge.config(text=pbadge); lbl_preset_desc.config(text=f"{pn}   •   {pdesc}")
            for i, b in enumerate(preset_btns):
                pr = PRESETS[i]; lbl = tr(lang, f"preset_{pr['id']}_s")
                if pr.get("global_pool"):
                    gv = global_cfg["target_notes"]; lbl = f"POOL {gv/1_000_000:.1f}M" if gv >= 1_000_000 else f"POOL {gv//1000}K"
                elif pr.get("custom") and custom_cfg["configured"]:
                    v = custom_cfg["value"]
                    lbl = f"{v/1_000_000:.1f}M" if (custom_cfg["mode"] == "target_notes" and v >= 1_000_000) else (f"{v//1000}K" if (custom_cfg["mode"] == "target_notes" and v >= 1000) else f"{v:g}")
                act = (i == state["p_idx"])
                b.config(text=lbl, bg=(col["sec"] if act else col["card2"]), fg=(col["btn_fg"] if act else col["txt"]), font=("Segoe UI", 9, "bold" if act else "normal"))

            def _set_tog(btn, title, on, on_k="on"):
                btn.config(text=f"{title}: {tr(lang, on_k if on else 'off')}", bg=(col["grn"] if on else col["card2"]), fg=(col["btn_fg"] if on else col["mut"]))
            _set_tog(btn_anti, tr(lang, "p_anti"), state["adaptive_spam"]); _set_tog(btn_fin, tr(lang, "p_fin"), state["protect_finale"], "on_bal")
            btn_sus.config(text=f"{tr(lang, 'p_sus')}: {tr(lang, 'sus_' + str(state['sus_mode']))}", bg=(col["ylw"] if state["sus_mode"] else col["card2"]), fg=(col["btn_fg"] if state["sus_mode"] else col["txt"]))
            _set_tog(btn_ign, tr(lang, "p_ign"), state["ignore_event"]); _set_tog(btn_bak, tr(lang, "p_bak"), state["bak"])
            ram_mb = get_active_ram_mb(state["d_idx"]); risk = evaluate_ram_risk(ram_mb, pc)
            btn_ram.config(text=f"RAM: {ram_mb}MB", bg=(col["red"] if (risk and risk["level"] == "CRITICAL") else (col["ylw"] if risk else col["card2"])), fg=(col["btn_fg"] if risk else col["pri"]))
            if risk: lbl_ram_warn.config(text=risk["short"]); lbl_ram_warn.pack(fill="x", padx=12, pady=(0, 6))
            else: lbl_ram_warn.pack_forget()
            btn_thm.config(text=f"🎨 {THEMES[state['theme_idx']]['name']}"); btn_lng.config(text=f"🌐 {LANG_LABELS[lang]}")
            lbl_files_title.config(text=tr(lang, "files_hdr")); lbl_bot_title.config(text=tr(lang, "bot_hdr"))
            btn_f_all.config(text=tr(lang, "gui_all")); btn_f_noev.config(text=tr(lang, "gui_no_ev"))
            btn_run.config(text=tr(lang, "gui_run")); btn_insp.config(text=tr(lang, "gui_insp")); btn_scan.config(text=tr(lang, "gui_scan"))
            btn_bak_m.config(text=tr(lang, "gui_bak")); btn_save.config(text=tr(lang, "gui_save")); btn_cmd.config(text=tr(lang, "gui_cmd"))
            refresh_files()

        def _render_header_60fps(tick):
            col = C(); cw, ch = max(600, hdr_canvas.winfo_width()), max(70, hdr_canvas.winfo_height()); hdr_canvas.delete("all")
            pts, pts2 = [], []
            for x in range(0, cw + 12, 12):
                pts.extend((x, ch - 12 + math.sin(x * 0.025 + tick * 0.14) * 5.0 + math.cos(x * 0.012 - tick * 0.09) * 3.0))
                pts2.extend((x, ch - 12 + math.cos(x * 0.022 - tick * 0.11) * 4.5))
            if len(pts) >= 4: hdr_canvas.create_line(*pts, fill=col["pri"], width=2, smooth=True)
            if len(pts2) >= 4: hdr_canvas.create_line(*pts2, fill=col["sec"], width=1, smooth=True)
            hdr_canvas.create_text(18, 26, text=f"OTFC {VERSION_TAG}", anchor="w", fill=col["pri"], font=("Segoe UI", 22, "bold"))
            hdr_canvas.create_text(215, 28, text="OPTIMIZE TOOL FOR FNF CHART", anchor="w", fill=col["sec"], font=("Segoe UI", 10, "bold"))
            hdr_canvas.create_text(18, 52, text=f"CPU: {pc['cpu'][:42]}   •   GPU: {pc['gpu'][:36]}", anchor="w", fill=col["mut"], font=("Consolas", 9))
            _, av_r, ld = get_ram_stats()
            if av_r <= 0: av_r, ld = pc["av_ram"], pc["load"]
            eng_col = col["grn"] if _fast_json is not None else col["ylw"]
            hdr_canvas.create_text(cw - 16, 20, text=f"JSON: {JSON_ENGINE}  •  ANIM: {anim.alloc_mb} MB (60 FPS)  •  {datetime.now().strftime('%H:%M:%S')}", anchor="e", fill=eng_col, font=("Consolas", 9, "bold"))
            hdr_canvas.create_text(cw - 16, 42, text=f"RAM: {ld}% ({av_r:.1f}/{pc['tot_ram']:.1f} GB)  •  DISK: {pc['disk_spd']:.0f} MB/s", anchor="e", fill=col["txt"], font=("Consolas", 9))

        def _render_graphs_60fps(tick, j_snap):
            col, lang = C(), state["lang"]
            cw, ch = max(420, graph_canvas.winfo_width()), max(180, graph_canvas.winfo_height()); graph_canvas.delete("all")
            running = j_snap["running"]
            anim_vars["disp_pct"] += ((j_snap["phase_pct"] if running else 0.0) - anim_vars["disp_pct"]) * 0.28
            graph_canvas.create_text(14, 14, text=tr(lang, "gui_graph_live" if running else "gui_graph_prev"), anchor="w", fill=col["pri"], font=("Segoe UI", 10, "bold"))

            if running:
                graph_canvas.create_text(cw - 14, 14, text=f"[{j_snap['cur_idx']}/{j_snap['total_cnt']}] {j_snap['fn']} • {j_snap['phase_title']}"[:48], anchor="e", fill=col["sec"], font=("Consolas", 9, "bold"))
                bx0, bx1, by0, by1 = 14, cw - 14, 32, 48
                graph_canvas.create_rectangle(bx0, by0, bx1, by1, fill=col["card2"], outline=col["brd"])
                fw = max(0, (bx1 - bx0) * (min(100.0, anim_vars["disp_pct"]) / 100.0))
                if fw > 2:
                    graph_canvas.create_rectangle(bx0 + 1, by0 + 1, bx0 + fw, by1 - 1, fill=col["grn"], outline="")
                    sx = bx0 + ((tick * 12) % max(10, int(fw)))
                    graph_canvas.create_rectangle(sx, by0 + 1, min(bx0 + fw, sx + 22), by1 - 1, fill=col["pri"], outline="")
                graph_canvas.create_text((bx0 + bx1) / 2, (by0 + by1) / 2, text=f"{anim_vars['disp_pct']:5.1f}%  ({j_snap['tot_in']:,} -> {j_snap['tot_out']:,} {tr(lang, 'notes_w')})", fill=col["txt"], font=("Consolas", 8, "bold"))
            else:
                graph_canvas.create_text(cw - 14, 14, text=(cur_file[0] or tr(lang, "no_json"))[:42], anchor="e", fill=col["mut"], font=("Consolas", 9))

            gx0, gy0, gx1, gy1 = 14, (58 if running else 36), int(cw * 0.64), ch - 14
            graph_canvas.create_rectangle(gx0, gy0, gx1, gy1, fill=col["card"], outline=col["brd"])
            for g_i in range(1, 4):
                gy = gy0 + ((gy1 - gy0) * g_i) / 4
                graph_canvas.create_line(gx0 + 1, gy, gx1 - 1, gy, fill=col["card2"], dash=(3, 4))

            if running and j_snap["spd_hist"]:
                vals = j_snap["spd_hist"]; mx = max(1.0, max(vals)); pts = []; gw, gh = gx1 - gx0 - 16, gy1 - gy0 - 22
                for idx_v, v in enumerate(vals): pts.extend((gx0 + 8 + (idx_v / max(1, len(vals) - 1)) * gw, gy1 - 8 - (v / mx) * gh))
                if len(pts) >= 4:
                    graph_canvas.create_polygon(*([gx0 + 8, gy1 - 8] + pts + [pts[-2], gy1 - 8]), fill=col["card2"], outline="")
                    graph_canvas.create_line(*pts, fill=col["pri"], width=2, smooth=True)
                graph_canvas.create_text(gx0 + 10, gy0 + 10, text=f"THROUGHPUT: {vals[-1]:.1f} MB/s", anchor="w", fill=col["pri"], font=("Consolas", 8, "bold"))
                target_lanes = j_snap["lane_counts"]
            else:
                cfn = cur_file[0]
                curve, target_lanes = quick_sample_curve(cfn, os.path.getsize(cfn)) if (cfn and os.path.isfile(cfn)) else ([0.15 + 0.1 * math.sin(i * 0.5 + tick * 0.08) for i in range(24)], [1, 1, 1, 1])
                gw, gh = gx1 - gx0 - 16, gy1 - gy0 - 24; bw_x = gw / len(curve); pts = []
                for idx_v, r in enumerate(curve):
                    rr = max(0.05, min(1.0, r + 0.03 * math.sin(tick * 0.12 + idx_v * 0.6)))
                    bx, by = gx0 + 8 + idx_v * bw_x, gy1 - 8 - rr * gh
                    b_col = col["red"] if rr >= 0.78 else (col["sec"] if rr >= 0.50 else (col["ylw"] if rr >= 0.28 else col["pri"]))
                    graph_canvas.create_rectangle(bx + 1, by, bx + max(3, bw_x - 2), gy1 - 8, fill=b_col, outline="")
                    pts.extend((bx + bw_x * 0.5, by))
                if len(pts) >= 4: graph_canvas.create_line(*pts, fill=col["txt"], width=1, smooth=True)
                graph_canvas.create_text(gx0 + 10, gy0 + 10, text="SONG DENSITY WAVE", anchor="w", fill=col["mut"], font=("Consolas", 8, "bold"))

            ex0, ey0, ex1, ey1 = gx1 + 10, gy0, cw - 14, gy1
            graph_canvas.create_rectangle(ex0, ey0, ex1, ey1, fill=col["card"], outline=col["brd"])
            graph_canvas.create_text((ex0 + ex1) / 2, ey0 + 10, text="4-LANE RADAR", fill=col["mut"], font=("Consolas", 8, "bold"))
            mx_l = max(1, max(target_lanes) if target_lanes else 1)
            syms, lcols, ew, eh = ("←", "↓", "↑", "→"), (col["sec"], col["pri"], col["grn"], col["red"]), (ex1 - ex0 - 20) / 4, ey1 - ey0 - 38
            for li in range(4):
                th = (target_lanes[li] / mx_l) if target_lanes else 0.25
                if not running: th = max(0.15, min(1.0, th + 0.07 * math.sin(tick * 0.14 + li * 1.4)))
                anim_vars["disp_lanes"][li] += (th - anim_vars["disp_lanes"][li]) * 0.22
                hc = anim_vars["disp_lanes"][li] * eh; xl, xr, yb = ex0 + 10 + li * ew + 4, ex0 + 10 + (li + 1) * ew - 4, ey1 - 18
                graph_canvas.create_rectangle(xl, yb - hc, xr, yb, fill=lcols[li], outline="")
                graph_canvas.create_rectangle(xl, yb - hc - 3, xr, yb - hc, fill=col["txt"], outline="")
                graph_canvas.create_text((xl + xr) / 2, ey1 - 9, text=syms[li], fill=lcols[li], font=("Segoe UI", 10, "bold"))

        last_rendered_bot = [-1, state["lang"]]

        def _render_bot_box(j_snap):
            col, lang = C(), state["lang"]
            has_f = bool(cur_file[0]) or j_snap["running"]
            n_val = max(j_snap["tot_in"], anim_vars["last_note_est"]) if j_snap["running"] else anim_vars["last_note_est"]
            ex_v = True if j_snap["running"] else anim_vars["last_exact"]
            lbl_bot_tag.config(
                text=(f"{n_val:,} {tr(lang, 'notes_w')} ({tr(lang, 'cat_exact' if ex_v else 'cat_est')})" if has_f else f"● {tr(lang, 'bot_online')}"),
                fg=(col["red"] if n_val > 17_000_000 else (col["sec"] if n_val >= 2_000_000 else col["pri"]))
            )
            msgs = bot.snapshot()
            if len(msgs) != last_rendered_bot[0] or last_rendered_bot[1] != lang:
                last_rendered_bot[0], last_rendered_bot[1] = len(msgs), lang
                bot_text.config(state="normal"); bot_text.delete("1.0", "end")
                for tk_k, ck in (("red", "red"), ("yellow", "ylw"), ("magenta", "sec"), ("green", "grn"), ("cyan", "pri"), ("slate", "mut"), ("info", "txt")):
                    bot_text.tag_configure(tk_k, foreground=col[ck])
                bot_text.tag_configure("ts", foreground=col["mut"]); bot_text.tag_configure("bot", foreground=col["pri"], font=("Consolas", 9, "bold"))
                for ts, kind, msg in msgs[-18:]:
                    bot_text.insert("end", f"[{ts[3:]}] ", "ts"); bot_text.insert("end", "BOT: ", "bot")
                    bot_text.insert("end", msg + "\n", kind if kind in ("red", "yellow", "magenta", "green", "cyan", "slate") else "info")
                bot_text.see("end"); bot_text.config(state="disabled")

        def tick_60fps():
            anim_vars["tick"] += 1
            t, col, lang = anim_vars["tick"], C(), state["lang"]
            with job_lock:
                j_snap = {k: (list(job[k]) if isinstance(job[k], list) else job[k]) for k in ("running", "kind", "phase_num", "phase_title", "phase_pct", "bytes_read", "bytes_written", "tot_in", "tot_out", "cur_idx", "total_cnt", "fn", "spd_hist", "lane_counts", "done_payload", "error")}
                job["done_payload"] = None; job["error"] = None

            if j_snap["error"]:
                messagebox.showerror("Error", j_snap["error"], parent=root); _set_status("Error occurred!", "err")
            elif j_snap["done_payload"]:
                dp = j_snap["done_payload"]
                if dp[0] == "inspect":
                    bot.react_notes(dp[2]["total_notes"], True, lang, ctx_key=f"insp:{dp[1]}", force=True)
                    gui_show_inspector_modal(dp[1], dp[2])
                elif dp[0] == "scan_only":
                    bot.react_notes(sum(x["total_notes"] for x in dp[1]), True, lang, ctx_key="scan_f", force=True)
                    gui_show_scan_modal(dp[1])
                elif dp[0] == "pool_ready":
                    _, sc, q_files, ram_p = dp
                    tgts = gui_global_plan_modal(sc)
                    if tgts is None:
                        for it in sc:
                            if it.get("cache"): it["cache"].clear()
                            it["cache"] = it["parsed_root"] = None
                        _set_status("Global pool cancelled.", "info")
                    else:
                        pmap, preset = {it["fn"]: it for it in sc}, PRESETS[state["p_idx"]]
                        with job_lock: job.update({"running": True, "kind": "opt", "batch_t0": time.perf_counter(), "phase_t0": time.perf_counter(), "phase_num": 1, "phase_title": "WRITING POOL...", "phase_pct": 0.0, "spd_hist": [], "done_payload": None, "error": None})
                        def _pool_exec():
                            logs, bt0 = [], time.perf_counter()
                            try:
                                for qi, qfn in enumerate(q_files, 1):
                                    with job_lock: job.update({"cur_idx": qi, "total_cnt": len(q_files), "fn": qfn, "phase_pct": 0.0, "phase_t0": time.perf_counter(), "spd_hist": []})
                                    def _hk(d):
                                        with job_lock:
                                            job.update(d); dt = max(0.01, time.perf_counter() - (d.get("phase_t0") or job["phase_t0"]))
                                            if d.get("bytes_read", 0) > 0:
                                                job["spd_hist"].append((d["bytes_read"] / (1024 * 1024)) / dt)
                                                if len(job["spd_hist"]) > 48: del job["spd_hist"][0]
                                    logs.append(run_core_compression(qfn, preset, ram_p, state["bak"], state["protect_finale"], state["adaptive_spam"], state["sus_mode"], lang, exact_target_override=tgts[qfn], pre_scan=pmap.get(qfn), progress_hook=_hk))
                                with job_lock: job.update({"running": False, "done_payload": ("opt", logs, time.perf_counter() - bt0)})
                            except Exception:
                                with job_lock: job.update({"running": False, "error": traceback.format_exc()})
                        threading.Thread(target=_pool_exec, daemon=True).start()
                elif dp[0] == "opt":
                    _, logs, el = dp
                    tni, tno = sum(x[3] for x in logs), sum(x[4] for x in logs)
                    toz, tnz = sum(x[1] for x in logs), sum(x[2] for x in logs)
                    rat = max(0.0, (1.0 - (tnz / max(1, toz))) * 100.0) if toz > 0 else 0.0
                    if tni > tno:
                        bot.push(tr(lang, "bot_win_1", cut=tni - tno, pct=rat), "green")
                        bot.push(tr(lang, "bot_win_2" if state["bak"] else "bot_win_nobak"), "cyan")
                        _set_status(f"{tni:,} -> {tno:,} {tr(lang, 'notes_w')} ({fmt_time(el)})", "ok")
                    else:
                        bot.push(tr(lang, "bot_zero"), "yellow"); _set_status(f"0 notes cut ({fmt_time(el)})", "warn")
                    refresh_files(); gui_show_summary_modal(logs, el)

            if not j_snap["running"] and t % 12 == 0:
                io_b = get_ram_budget_params(get_active_ram_mb(state["d_idx"]))["io_buf"]
                vs = [f for f in selected_set if not (state["ignore_event"] and is_event_file(f))]
                fmap = {fn: sz for fn, sz in gui_files}
                if vs:
                    tot_c, ex_c = 0, True
                    for sfn in vs:
                        if sfn in fmap:
                            cn, cex = quick_estimate_notes(sfn, fmap[sfn], io_b)
                            tot_c += cn
                            if not cex: ex_c = False
                    anim_vars["last_note_est"], anim_vars["last_exact"] = tot_c, ex_c
                    bot.react_notes(tot_c, True, lang, ctx_key=f"g_sel:{len(vs)}")
                elif cur_file[0] and cur_file[0] in fmap:
                    cn, cex = quick_estimate_notes(cur_file[0], fmap[cur_file[0]], io_b)
                    anim_vars["last_note_est"], anim_vars["last_exact"] = cn, cex
                    bot.react_notes(cn, True, lang, ctx_key=f"g_f:{cur_file[0]}")
                else:
                    anim_vars["last_note_est"], anim_vars["last_exact"] = 0, False
                    bot.react_notes(0, False, lang, ctx_key="g_empty")
                bot.maybe_idle_tip(lang)

            btn_run.config(bg=(col["grn"] if (t // 24) % 2 == 0 else col["pri"]) if not j_snap["running"] else col["card2"], fg=col["btn_fg"] if not j_snap["running"] else col["mut"])
            lbl_status.config(text=f"● {status_info[0]}", fg=(col["grn"] if status_info[1] == "ok" else (col["ylw"] if status_info[1] == "warn" else (col["red"] if status_info[1] == "err" else col["pri"]))))
            _render_header_60fps(t); _render_graphs_60fps(t, j_snap); _render_bot_box(j_snap)
            root.after(16, tick_60fps)

        restyle_widgets(); refresh_ui_texts()
        root.protocol("WM_DELETE_WINDOW", lambda: (nav_result.__setitem__("next", "quit"), root.destroy()))
        root.after(30, tick_60fps); root.mainloop()
        return nav_result["next"]

    # =========================================================================
    #                         ИНТЕРФЕЙС #2: CMD / ТЕРМИНАЛ TUI
    # =========================================================================

    def run_cmd_studio(state, pc):
        _ensure_cmd_size(); _set_console_visible(True)
        if pc.get("lazy_scan"):
            pc["lazy_scan"] = False; pc["gpu"] = detect_gpu(); pc["disk_spd"] = run_disk_benchmark()

        def get_cmd_ram_warn(ram_mb):
            r = evaluate_ram_risk(ram_mb, pc)
            if not r: return None
            col = UI.RED if r["level"] == "CRITICAL" else UI.YELLOW
            return {"level": r["level"], "title": r["title"], "lines": r["lines"], "short": f"{col}{UI.BOLD}{r['short']}{UI.RESET}"}

        def render_screen(lines, force_clear=False):
            with anim.render_lock:
                _, _, cols, rows = get_layout()
                changed = force_clear or (cols != last_term[0]) or (rows != last_term[1])
                last_term[0], last_term[1] = cols, rows
                sys.stdout.write(("\033[?25l\033[2J\033[H" if changed else "\033[?25l\033[H") + "\n".join(l + "\033[K" for l in lines) + "\033[J")
                sys.stdout.flush()

        def get_layout():
            ts = shutil.get_terminal_size((126, 46))
            return max(96, min(138, ts.columns - 2)), max(34, ts.lines), ts.columns, ts.lines

        def vis_len(s): return len(ANSI_RE.sub("", s))

        def clip_ansi(s, max_w):
            if max_w <= 0: return ""
            if vis_len(s) <= max_w: return s
            out, vis, target, i, n = [], 0, max(0, max_w - 1), 0, len(s)
            while i < n:
                if s[i] == "\x1b":
                    m = ANSI_RE.match(s, i)
                    if m: out.append(m.group(0)); i = m.end(); continue
                if vis >= target: break
                out.append(s[i]); vis += 1; i += 1
            return "".join(out) + "…" + UI.RESET

        def pad_ansi(s, width, align="left"):
            vl = vis_len(s)
            if vl > width: s = clip_ansi(s, width); vl = vis_len(s)
            diff = max(0, width - vl)
            if align == "right": return (" " * diff) + s
            if align == "center": l = diff // 2; return (" " * l) + s + (" " * (diff - l))
            return s + (" " * diff)

        def box_top(w, title="", right_tag=""):
            left = f"═ {UI.CYAN}{UI.BOLD}{title}{UI.RESET}{UI.BORDER} " if title else ""
            right = f" {right_tag} {UI.BORDER}═" if right_tag else ""
            return f"  {UI.BORDER}╔{left}{'═' * max(1, (w - 2) - vis_len(left) - vis_len(right))}{right}╗{UI.RESET}"

        def box_mid(w, title="", right_tag=""):
            left = f"═ {UI.CYAN}{UI.BOLD}{title}{UI.RESET}{UI.BORDER} " if title else ""
            right = f" {right_tag} {UI.BORDER}═" if right_tag else ""
            return f"  {UI.BORDER}╠{left}{'═' * max(1, (w - 2) - vis_len(left) - vis_len(right))}{right}╣{UI.RESET}"

        def box_bot(w): return f"  {UI.BORDER}╚{'═' * (w - 2)}╝{UI.RESET}"

        def box_row(w, content="", bg="", align="left"):
            txt = pad_ansi(content, w - 4, align=align)
            if bg: txt = txt.replace(UI.RESET, UI.RESET + bg); return f"  {UI.BORDER}║{bg} {txt} {UI.RESET}{UI.BORDER}║{UI.RESET}"
            return f"  {UI.BORDER}║{UI.RESET} {txt} {UI.BORDER}║{UI.RESET}"

        def box_split_row(w, left_txt, right_txt):
            inner = w - 4; lw = (inner - 3) // 2
            return box_row(w, f"{pad_ansi(left_txt, lw)} {UI.GRID}│{UI.RESET} {pad_ansi(right_txt, inner - 3 - lw)}")

        def card_top(iw, title="", right_tag="", border_col=None):
            bc = border_col or UI.CARD
            left = f"─ {UI.CYAN}{UI.BOLD}{title}{UI.RESET}{bc} " if title else ""
            right = f" {right_tag} {bc}─" if right_tag else ""
            return f"{bc}╭{left}{'─' * max(1, iw - 2 - vis_len(left) - vis_len(right))}{right}╮{UI.RESET}"

        def card_row(iw, content="", bg="", align="left", border_col=None):
            bc = border_col or UI.CARD; txt = pad_ansi(content, iw - 4, align=align)
            if bg: txt = txt.replace(UI.RESET, UI.RESET + bg); return f"{bc}│{bg} {txt} {UI.RESET}{bc}│{UI.RESET}"
            return f"{bc}│{UI.RESET} {txt} {bc}│{UI.RESET}"

        def card_bot(iw, border_col=None): return f"{border_col or UI.CARD}╰{'─' * (iw - 2)}╯{UI.RESET}"

        def make_smooth_bar(pct, width, fg_fill=None, fg_empty=None):
            ff, fe = fg_fill or UI.GREEN, fg_empty or UI.GRID
            pct = max(0.0, min(100.0, pct)); e = int(round((pct / 100.0) * width * 8)); full, rem = e // 8, e % 8
            if full >= width: return f"{ff}{'█' * width}{UI.RESET}"
            part = SUB_BLOCKS[rem] if rem > 0 else ""
            return f"{ff}{'█' * full}{part}{fe}{'░' * max(0, width - full - (1 if part else 0))}{UI.RESET}"

        def make_sparkline(vals, width):
            if not vals: return f"{UI.GRID}{'▁' * width}{UI.RESET}"
            tail = vals[-width:]; mx = max(tail) if max(tail) > 0 else 1.0
            return f"{UI.GRID}{'▁' * max(0, width - len(tail))}" + "".join(f"{UI.GREEN if min(7, max(0, int((v / mx) * 7.99))) >= 5 else (UI.CYAN if min(7, max(0, int((v / mx) * 7.99))) >= 3 else UI.YELLOW)}{SPARK_BARS[min(7, max(0, int((v / mx) * 7.99)))]}" for v in tail) + UI.RESET

        def make_wave_line(width, tick):
            pos = tick % max(2, width)
            return "".join((f"{UI.MAGENTA}{UI.BOLD}◆" if abs(i - pos) == 0 else (f"{UI.CYAN}◈" if abs(i - pos) == 1 else (f"{UI.CYAN}─" if abs(i - pos) == 2 else f"{UI.GRID}·"))) for i in range(width)) + UI.RESET

        def make_header_block(w, subtitle="OPTIMIZE TOOL FOR FNF CHART", theme_name="CYBER NEON", tick=0, lang="ru"):
            inner = w - 4; eng_col = UI.GREEN if _fast_json is not None else UI.YELLOW
            right_pill = f"{UI.CYAN}{PULSE_DOTS[tick % 4]}{UI.RESET} {eng_col}{JSON_ENGINE}{UI.RESET}  {UI.GRID}│{UI.RESET}  {UI.GREEN}ANIM:{anim.alloc_mb}MB{UI.RESET}  {UI.GRID}│{UI.RESET}  {UI.SLATE}{datetime.now().strftime('%H:%M:%S')}{UI.RESET}"
            lines = [box_top(w, f"OTFC {VERSION_TAG} • {theme_name}", right_pill), box_row(w)]
            sub_fancy = f"{UI.MAGENTA}{PULSE_DOTS[tick % 4]} {UI.CYAN}{UI.BOLD}O P T I M I Z E{UI.RESET}  {UI.BLUE}{UI.BOLD}T O O L{UI.RESET}  {UI.VIOLET}{UI.BOLD}F O R{UI.RESET}  {UI.MAGENTA}{UI.BOLD}F N F{UI.RESET}  {UI.GREEN}{UI.BOLD}C H A R T{UI.RESET}  {UI.YELLOW}{UI.BOLD}[{VERSION_TAG}]{UI.MAGENTA} {PULSE_DOTS[(tick + 2) % 4]}{UI.RESET}"
            if inner >= 108:
                av_ram, load = pc.get("av_ram", 0.0), pc.get("load", 0); left_w, rw = 58, inner - 63
                ram_col = UI.RED if load > 80 else (UI.YELLOW if load > 65 else UI.GREEN)
                meta = (
                    f"{UI.CYAN}{UI.BOLD}OTFC {VERSION_TAG}{UI.RESET}  {UI.SLATE}[{LANG_LABELS[lang]}] [CMD]{UI.RESET}",
                    f"{UI.SLATE}CPU  :{UI.RESET} {UI.WHITE}{clip_ansi(pc['cpu'], rw - 14)} ({pc['threads']}t){UI.RESET}",
                    f"{UI.SLATE}GPU  :{UI.RESET} {UI.WHITE}{clip_ansi(pc['gpu'], rw - 7)}{UI.RESET}",
                    f"{UI.SLATE}{tr(lang, 'ram'):<5}:{UI.RESET} [{make_smooth_bar(load, 8, ram_col)}] {ram_col}{load}%{UI.RESET} {UI.SLATE}({av_ram:.1f}/{pc['tot_ram']:.1f} GB){UI.RESET}",
                    f"{UI.SLATE}{tr(lang, 'disk'):<5}:{UI.RESET} {UI.CYAN}{pc['disk_spd']:.0f} MB/s{UI.RESET}  {UI.GRID}│{UI.RESET}  {pc['verdict_short']}",
                    f"{UI.SLATE}{tr(lang, 'dir'):<5}:{UI.RESET} {UI.YELLOW}{clip_ansi(os.path.basename(os.getcwd()) or os.getcwd(), rw - 7)}{UI.RESET}",
                )
                for i in range(6):
                    g_col = LOGO_GRAD[(i + (tick // 3)) % 6] if tick > 0 else LOGO_GRAD[i]
                    lines.append(box_row(w, f"{pad_ansi(f'{g_col}{UI.BOLD}{LOGO_RAW[i]}{UI.RESET}', left_w, align='center')}  {UI.GRID}│{UI.RESET}  {pad_ansi(meta[i], rw)}"))
                lines.append(box_row(w, f"{pad_ansi(sub_fancy, left_w, align='center')}  {UI.GRID}│{UI.RESET}  {pad_ansi(make_wave_line(min(44, rw), tick), rw, align='center')}"))
            else:
                for i, row_txt in enumerate(LOGO_RAW): lines.append(box_row(w, f"{LOGO_GRAD[i]}{UI.BOLD}{row_txt}{UI.RESET}", align="center"))
                lines.append(box_row(w, sub_fancy, align="center"))
            lines.append(box_row(w))
            return lines

        def render_bot_chat_card(cw, ch, bot_msgs, note_count, is_exact, has_file, is_victory, lang, tick, is_busy=False):
            inner = max(20, cw - 4)
            mcol, bcol = (UI.GREEN, UI.GREEN) if is_victory else (((UI.YELLOW if tick % 2 else UI.RED), UI.RED) if (note_count > 17_000_000 and has_file) else ((UI.MAGENTA, UI.MAGENTA) if (note_count >= 2_000_000 and has_file) else ((UI.YELLOW, UI.YELLOW) if (note_count >= 600_000 and has_file) else ((UI.CYAN, UI.CARD) if has_file else (UI.SLATE, UI.CARD)))))
            tag_r = f"{mcol}{UI.BOLD}{note_count:,} {tr(lang, 'notes_w')}{UI.RESET} {UI.SLATE}({tr(lang, 'cat_exact' if is_exact else 'cat_est')}){UI.RESET}" if (has_file or is_victory) else f"{UI.GREEN}● {tr(lang, 'bot_online')}{UI.RESET}"
            out = [card_top(cw, tr(lang, "bot_hdr"), tag_r, border_col=bcol)]; max_body = max(4, ch - 4)
            col_map = {"red": UI.RED, "yellow": UI.YELLOW, "magenta": UI.MAGENTA, "green": UI.GREEN, "cyan": UI.CYAN, "slate": UI.SLATE, "info": UI.WHITE}
            rlines = []
            for ts, kind, msg in bot_msgs[-10:]:
                tc, pfx = col_map.get(kind, UI.WHITE), f"[{ts[3:]}] BOT: "
                for wi, wl in enumerate(_wrap_text(msg, max(10, inner - len(pfx)))):
                    rlines.append(f"{UI.SLATE}[{ts[3:]}]{UI.RESET} {mcol}{UI.BOLD}BOT:{UI.RESET} {tc}{wl}{UI.RESET}" if wi == 0 else (" " * len(pfx)) + f"{tc}{wl}{UI.RESET}")
            vis = rlines[-max_body:]
            for vl in vis: out.append(card_row(cw, vl, border_col=bcol))
            for _ in range(max_body - len(vis)): out.append(card_row(cw, "", border_col=bcol))
            dots = "." * ((tick % 3) + 1) + (" " * (2 - (tick % 3)))
            foot = f"{UI.CYAN}{SPINNER[tick % 4]}{UI.RESET} {UI.SLATE}{tr(lang, 'bot_typing')}{dots}{UI.RESET}  {make_wave_line(max(6, inner - 24), tick)}" if (is_busy or (tick % 16) < 6) else f"{UI.GREEN}●{UI.RESET} {UI.SLATE}{tr(lang, 'bot_online')} {UI.RESET} {make_wave_line(max(6, inner - 14), tick)}"
            out.extend((card_row(cw, foot, border_col=bcol), card_bot(cw, border_col=bcol)))
            return out

        def read_key():
            if msvcrt is None: return "QUIT"
            k = msvcrt.getwch()
            if k in ("\x00", "\xe0"):
                return {"H": "UP", "P": "DOWN", "K": "LEFT", "M": "RIGHT", "I": "PGUP", "Q": "PGDN", "G": "HOME", "O": "END", ";": "HELP"}.get(msvcrt.getwch(), "")
            if k == " ": return "SPACE"
            if k in ("\r", "\n"): return "ENTER"
            if k in ("?", "/"): return "HELP"
            if k in ("1", "2", "3", "4", "5", "6", "7", "8"): return f"PRESET_{k}"
            return {
                "a": "ALL", "ф": "ALL", "x": "ALL_NO_EVENT", "ч": "ALL_NO_EVENT", "e": "IGN_EVENT", "у": "IGN_EVENT",
                "l": "FINALE", "д": "FINALE", "g": "ADAPTIVE", "п": "ADAPTIVE", "w": "SUSTAIN", "ц": "SUSTAIN",
                "d": "GLOBAL_POOL", "в": "GLOBAL_POOL", "v": "SCAN_ALL", "м": "SCAN_ALL", "f": "LANG", "а": "LANG",
                "z": "SWITCH_GUI", "я": "SWITCH_GUI", "c": "CUSTOM", "с": "CUSTOM", "m": "MAX_NOTES", "ь": "MAX_NOTES",
                "b": "BAK", "и": "BAK", "r": "RESTORE", "к": "RESTORE", "u": "DEL_BAK", "г": "DEL_BAK",
                "h": "RAM_NEXT", "р": "RAM_NEXT", "o": "RAM_CUSTOM", "щ": "RAM_CUSTOM", "k": "THEME", "л": "THEME",
                "i": "INFO", "ш": "INFO", "t": "TEST", "е": "TEST", "s": "S", "ы": "S", "p": "SAVE_PRESET", "з": "SAVE_PRESET",
                "y": "YES", "н": "YES", "n": "NO", "т": "NO", "q": "QUIT", "й": "QUIT", "\x1b": "ESC", "\x03": "QUIT",
            }.get(k.lower(), "")

        def poll_key(wait_sec=0.10):
            if msvcrt is None: time.sleep(wait_sec); return ""
            dl = time.perf_counter() + wait_sec
            while time.perf_counter() < dl:
                if msvcrt.kbhit(): return read_key()
                time.sleep(0.015)
            return ""

        def draw_main_hud(w, h, files, cur_idx, scroll_off, selected, status_msg, status_kind="info", anim_tick=0, cat_notes=0, cat_exact=False, cat_has_file=False):
            lang, tname = state["lang"], THEMES[state["theme_idx"]]["name"]
            lines = make_header_block(w, f"OPTIMIZE TOOL FOR FNF CHART • {VERSION_TAG}", tname, tick=anim_tick, lang=lang)
            iw = w - 4; p_title, p_badge, p_desc = get_preset_display(state)
            lines.extend((box_mid(w, tr(lang, "mode_hdr"), f"{UI.CYAN}{p_badge}{UI.RESET}"), box_row(w)))
            row1_items = []
            for idx_p, pr in enumerate(PRESETS):
                lbl = tr(lang, f"preset_{pr['id']}_s")
                if pr.get("global_pool"):
                    gv = global_cfg["target_notes"]; lbl = f"POOL {gv/1_000_000:.1f}M" if gv >= 1_000_000 else f"POOL {gv//1000}K"
                elif pr.get("custom") and custom_cfg["configured"]:
                    v = custom_cfg["value"]; lbl = f"{v/1_000_000:.1f}M" if (custom_cfg["mode"] == "target_notes" and v >= 1_000_000) else (f"{v//1000}K" if (custom_cfg["mode"] == "target_notes" and v >= 1000) else f"{v:g}")
                row1_items.append(f"{UI.MAGENTA}{UI.BOLD}▸[{idx_p + 1}] {lbl}{UI.RESET}" if idx_p == state["p_idx"] else f"{UI.SLATE}[{idx_p + 1}] {lbl}{UI.RESET}")
            lines.extend((box_row(w, "  " + "  ".join(row1_items)), box_row(w, f"  {UI.WHITE}{UI.BOLD}{p_title}{UI.RESET}   {UI.SLATE}•   {p_desc}{UI.RESET}"), box_row(w)))

            lines.extend((box_mid(w, tr(lang, "params_hdr"), f"{UI.SLATE}{tr(lang, 'cols_hint')}{UI.RESET}"), box_row(w)))
            def ft(on, k="on"): return f"{UI.GREEN}{UI.BOLD}{tr(lang, k)}{UI.RESET}" if on else f"{UI.SLATE}{tr(lang, 'off')}{UI.RESET}"
            sus_lbl, sus_col = tr(lang, f"sus_{state['sus_mode']}"), (UI.GREEN if state["sus_mode"] == 0 else (UI.YELLOW if state["sus_mode"] == 1 else UI.MAGENTA))
            ram_lbl, ram_mb = get_active_ram_label(state["d_idx"]), get_active_ram_mb(state["d_idx"])
            ram_risk = get_cmd_ram_warn(ram_mb)
            ram_col = UI.RED if (ram_risk and ram_risk["level"] == "CRITICAL") else (UI.YELLOW if ram_risk else UI.CYAN)
            pr_ex = os.path.isfile(PRESET_FILENAME)

            lines.append(box_split_row(w, f"  {UI.CYAN}[G]{UI.RESET} {pad_ansi(tr(lang, 'p_anti'), 20)} : {ft(state['adaptive_spam'])}", f"  {UI.CYAN}[B]{UI.RESET} {pad_ansi(tr(lang, 'p_bak'), 20)} : {ft(state['bak'])}"))
            lines.append(box_split_row(w, f"  {UI.CYAN}[L]{UI.RESET} {pad_ansi(tr(lang, 'p_fin'), 20)} : {ft(state['protect_finale'], 'on_bal')}", f"  {UI.CYAN}[H]{UI.RESET} {pad_ansi(tr(lang, 'p_ram'), 13)} {UI.SLATE}{tr(lang, 'o_input')}{UI.RESET} : {ram_col}{UI.BOLD}{ram_lbl}{UI.RESET}"))
            lines.append(box_split_row(w, f"  {UI.CYAN}[W]{UI.RESET} {pad_ansi(tr(lang, 'p_sus'), 20)} : {sus_col}{UI.BOLD}{sus_lbl}{UI.RESET}", f"  {UI.CYAN}[K]{UI.RESET} {pad_ansi(tr(lang, 'p_theme'), 20)} : {UI.MAGENTA}{UI.BOLD}{tname}{UI.RESET}"))
            lines.append(box_split_row(w, f"  {UI.CYAN}[E]{UI.RESET} {pad_ansi(tr(lang, 'p_ign'), 20)} : {ft(state['ignore_event'])}", f"  {UI.CYAN}[F]{UI.RESET} {pad_ansi(tr(lang, 'p_lang'), 20)} : {UI.CYAN}{UI.BOLD}{LANG_LABELS[lang]}{UI.RESET}  {UI.SLATE}([Z] GUI • [P] {tr(lang, 'saved' if pr_ex else 'not_saved')}){UI.RESET}"))
            if ram_risk: lines.append(box_row(w, f"  {ram_risk['short']}"))
            lines.append(box_row(w))

            valid_sel = [f for f in selected if not (state["ignore_event"] and is_event_file(f))]
            lines.append(box_mid(w, tr(lang, "files_hdr"), f"{tr(lang, 'selected')}: {UI.GREEN}{UI.BOLD}{len(valid_sel)}{UI.RESET} {UI.SLATE}({fmt_size(sum(sz for fn, sz in files if fn in valid_sel))}){UI.RESET}  {UI.GRID}│{UI.RESET}  {tr(lang, 'total_json')}: {UI.WHITE}{len(files)}{UI.RESET}"))

            avail_rows = max(4, h - len(lines) - 5); show_bot = (iw >= 110 and avail_rows >= 11); bot_snap = bot.snapshot()
            if show_bot:
                bot_w = 48; list_w = iw - bot_w - 2; panel_h = min(14, avail_rows)
                bot_lines = render_bot_chat_card(bot_w, panel_h, bot_snap, cat_notes, cat_exact, cat_has_file, False, lang, anim_tick)
                list_rows = []
                if not files: list_rows.extend(("", pad_ansi(f"{UI.YELLOW}{tr(lang, 'no_json')}{UI.RESET}", list_w, align="center")))
                else:
                    max_show = min(len(files), max(4, panel_h - 1)); end_idx = min(len(files), scroll_off + max_show); cur_ptr = "▸" if (anim_tick % 6) < 4 else "▹"
                    for i in range(scroll_off, end_idx):
                        fn, sz = files[i]; is_cur, is_ev, has_bak = (i == cur_idx), is_event_file(fn), os.path.exists(fn + ".bak"); ign = state["ignore_event"] and is_ev
                        chk = f"{UI.SLATE}[IGN]{UI.RESET}" if ign else (f"{UI.GREEN}{UI.BOLD}[✓]{UI.RESET}  " if fn in selected else f"{UI.SLATE}[ ]{UI.RESET}  ")
                        lf = f"{f'{UI.CYAN}{UI.BOLD}{cur_ptr}{UI.RESET}' if is_cur else ' '} {chk} {(UI.WHITE + UI.BOLD) if is_cur else (UI.SLATE if ign else UI.WHITE)}{clip_ansi(fn, max(16, list_w - 30))}{UI.RESET}{f' {UI.YELLOW}(ev){UI.RESET}' if is_ev else ''}{f' {UI.CYAN}[.bak]{UI.RESET}' if has_bak else ''}{f' {UI.SLATE}<10M{UI.RESET}' if (PRESETS[state['p_idx']].get('global_pool') and sz < GLOBAL_EXEMPT_BYTES) else ''}"
                        rf = f"{UI.CYAN if is_cur else UI.SLATE}{fmt_size(sz):>9}{UI.RESET}"
                        rt = lf + (" " * max(1, list_w - vis_len(lf) - vis_len(rf))) + rf
                        if is_cur: rt = UI.BG_ROW + pad_ansi(rt, list_w).replace(UI.RESET, UI.RESET + UI.BG_ROW) + UI.RESET
                        list_rows.append(rt)
                    if len(files) > max_show: list_rows.append(f"{UI.SLATE}  {scroll_off + 1}–{end_idx} / {len(files)}{UI.RESET}")
                for r_i in range(max(len(bot_lines), len(list_rows))):
                    lines.append(box_row(w, f"{pad_ansi(list_rows[r_i] if r_i < len(list_rows) else '', list_w)}  {pad_ansi(bot_lines[r_i] if r_i < len(bot_lines) else '', bot_w)}"))
            else:
                for i in range(scroll_off, min(len(files), scroll_off + max(3, avail_rows - 1))):
                    fn, sz = files[i]; is_cur = (i == cur_idx)
                    lf = f" {'▸' if is_cur else ' '} {f'{UI.GREEN}[✓]{UI.RESET}' if fn in selected else f'{UI.SLATE}[ ]{UI.RESET}'} {clip_ansi(fn, max(20, iw - 30))}"; rf = f"{fmt_size(sz):>10}"
                    lines.append(box_row(w, lf + (" " * max(1, iw - vis_len(lf) - len(rf))) + rf, bg=(UI.BG_ROW if is_cur else "")))
                if bot_snap: lines.append(box_row(w, f"  {UI.CYAN}{UI.BOLD}BOT:{UI.RESET} {bot_snap[-1][2]}"))

            lines.append(box_mid(w)); sp_s = SPINNER[anim_tick % 4]
            tag, msg_col = (f"{UI.BG_OK} {tr(lang, 'tag_ok')} {sp_s} {UI.RESET}", UI.GREEN) if status_kind == "ok" else ((f"{UI.BG_WARN} {tr(lang, 'tag_warn')} {sp_s} {UI.RESET}", UI.YELLOW) if status_kind == "warn" else ((f"{UI.BG_ERR} {tr(lang, 'tag_err')} {sp_s} {UI.RESET}", UI.RED) if status_kind == "err" else (f"{UI.BG_CAP} {tr(lang, 'tag_info')} {sp_s} {UI.RESET}", UI.WHITE)))
            lines.extend((box_row(w, f"  {tag}  {msg_col}{UI.BOLD}{status_msg}{UI.RESET}"), box_row(w, f"  {UI.CYAN}{tr(lang, 'bar_actions')}{UI.RESET}"), box_bot(w)))
            render_screen(lines)

        def cmd_process_queue(queue, preset, ram_p, tgt_map=None, pre_map=None):
            lang, tname, p_label = state["lang"], THEMES[state["theme_idx"]]["name"], get_preset_display(state)[0]
            flags_label = f"AC:{'ON' if state['adaptive_spam'] else 'OFF'} Fin30:{'ON' if state['protect_finale'] else 'OFF'} Sus:{state['sus_mode']} Bak:{'ON' if state['bak'] else 'OFF'}"
            batch_t0, logs, spd_hist = time.perf_counter(), [], []

            def _draw_proc(pl, tick):
                w, h, _, _ = get_layout(); iw = w - 4; show_side = (iw >= 110 and h >= 41); lw = (iw - 48) if show_side else iw
                lines = make_header_block(w, f"RAM TURBO {ram_p['ram_mb']} MB", tname, tick=tick, lang=lang)
                lines.extend((box_row(w, f"  {UI.BOLD}{p_label}{UI.RESET}   {UI.GRID}│{UI.RESET}   {flags_label}"), box_row(w)))
                bpct = ((pl["cur_idx"] - 1) + (pl["phase_pct"] / 100.0)) / max(1, len(queue)) * 100.0
                spd = (pl["bytes_read"] / (1024 * 1024)) / max(0.01, time.perf_counter() - pl["phase_t0"])
                if pl["phase_pct"] > 0.5:
                    spd_hist.append(spd)
                    if len(spd_hist) > 14: del spd_hist[0]
                lc = [
                    card_top(lw, f"{tr(lang, 'queue')} [{pl['cur_idx']}/{len(queue)}]", fmt_time(time.perf_counter() - batch_t0)),
                    card_row(lw, f"{tr(lang, 'total_prog')}: [{make_smooth_bar(bpct, max(12, lw - 32), UI.CYAN)}] {bpct:5.1f}%"),
                    card_bot(lw), "",
                    card_top(lw, f"{pl['fn']} ({fmt_size(pl['src_sz'])})", f"{pl['target_cap']:,}" if pl["target_cap"] else "STREAM"),
                    card_row(lw, f"{UI.CYAN}{SPINNER[tick % 4]}{UI.RESET} {pl['phase_title']}"),
                    card_row(lw, f"[{make_smooth_bar(pl['phase_pct'], max(14, lw - 20), UI.GREEN)}] {pl['phase_pct']:6.2f}%"),
                    card_row(lw, f"{tr(lang, 'speed')}: {UI.CYAN}{spd:5.1f} MB/s{UI.RESET} {make_sparkline(spd_hist, 10)} │ {pl['tot_in']:,}->{pl['tot_out']:,}"),
                    card_row(lw, make_wave_line(max(16, lw - 6), tick)),
                    card_bot(lw),
                ]
                if show_side:
                    bl = render_bot_chat_card(46, len(lc), pl["bot_msgs"], max(pl["tot_in"], pl["known_notes"]), True, True, False, lang, tick, is_busy=True)
                    for r_i in range(max(len(lc), len(bl))): lines.append(box_row(w, f"{pad_ansi(lc[r_i] if r_i < len(lc) else '', lw)}  {pad_ansi(bl[r_i] if r_i < len(bl) else '', 46)}"))
                else:
                    for row in lc: lines.append(box_row(w, row))
                lines.append(box_bot(w)); render_screen(lines)

            anim.start(_draw_proc, force_clear=True, cur_idx=1, fn=queue[0], src_sz=os.path.getsize(queue[0]), phase_title="PREPARE", phase_pct=0.0, bytes_read=0, tot_in=0, tot_out=0, target_cap=None, known_notes=0, phase_t0=time.perf_counter(), bot_msgs=bot.snapshot())
            try:
                for qi, qfn in enumerate(queue, 1):
                    spd_hist.clear(); anim.update(cur_idx=qi, fn=qfn, src_sz=os.path.getsize(qfn), phase_pct=0.0, phase_t0=time.perf_counter())
                    logs.append(run_core_compression(
                        qfn, preset, ram_p, state["bak"], state["protect_finale"], state["adaptive_spam"],
                        state["sus_mode"], lang, exact_target_override=(tgt_map[qfn] if tgt_map else None),
                        pre_scan=(pre_map.get(qfn) if pre_map else None),
                        progress_hook=lambda d: anim.update(**d, bot_msgs=bot.snapshot(), phase_t0=(d.get("phase_t0") or time.perf_counter()))
                    ))
            finally: anim.stop()

            el = time.perf_counter() - batch_t0
            tni, tno, toz, tnz = sum(x[3] for x in logs), sum(x[4] for x in logs), sum(x[1] for x in logs), sum(x[2] for x in logs)
            rat = max(0.0, (1.0 - (tnz / max(1, toz))) * 100.0) if toz > 0 else 0.0
            bot.push(tr(lang, "bot_win_1", cut=tni - tno, pct=rat) if tni > tno else tr(lang, "bot_zero"), "green" if tni > tno else "yellow")

            tick = 0
            while True:
                w, h, _, _ = get_layout(); iw = w - 4
                lines = make_header_block(w, f"{tr(lang, 'summary_title')} • {VERSION_TAG}", tname, tick=tick, lang=lang)
                lines.append(box_row(w, card_top(iw, f"{tr(lang, 'summary_card')} {VERSION_TAG}", fmt_time(el), border_col=UI.GREEN)))
                lines.append(box_row(w, card_row(iw, f"{tr(lang, 'files_cnt')}: {len(logs)}  │  {fmt_size(toz)} -> {fmt_size(tnz)} (-{rat:.1f}%)  │  {tni:,} -> {tno:,} {tr(lang, 'notes_w')}", border_col=UI.GREEN)))
                lines.append(box_row(w, card_bot(iw, border_col=UI.GREEN)))
                for c_fn, _, _, c_ni, c_no, c_rat, c_sec, _ in logs[:max(2, h - 22)]:
                    lines.append(box_row(w, f"  {UI.GREEN}✓{UI.RESET} {pad_ansi(c_fn, 26)}  {c_ni:>10,} -> {UI.GREEN}{c_no:>10,}{UI.RESET}  (-{c_rat:4.1f}%)  {fmt_time(c_sec)}"))
                lines.extend((box_row(w), box_row(w, f"  {UI.GREEN}{UI.BOLD}{tr(lang, 'back_hint')}{UI.RESET}"), box_bot(w)))
                render_screen(lines, force_clear=(tick == 0))
                rk = poll_key(0.11)
                if rk in ("QUIT", "ESC"): return False, logs, el
                if rk: return True, logs, el
                tick += 1

        files = get_json_list()
        selected, cur_idx, scroll_off = set(), 0, 0
        status_msg, status_kind = tr(state["lang"], "ready_msg", v=VERSION_TAG, je=JSON_ENGINE, mb=anim.alloc_mb), "info"
        force_redraw, anim_tick = True, 0
        bot.push(tr(state["lang"], "bot_hello", v=VERSION_TAG, je=JSON_ENGINE), "cyan")

        while True:
            lang = state["lang"]; w, h, _, _ = get_layout()
            if anim_tick % 10 == 0:
                _, av_r, ld = get_ram_stats()
                if av_r > 0: pc["av_ram"], pc["load"] = av_r, ld
            if anim_tick % 15 == 0: files = get_json_list()
            if files:
                cur_idx = max(0, min(len(files) - 1, cur_idx)); max_vis = max(4, min(13, h - 26))
                if cur_idx < scroll_off: scroll_off = cur_idx
                elif cur_idx >= scroll_off + max_vis: scroll_off = cur_idx - max_vis + 1
                scroll_off = max(0, min(scroll_off, max(0, len(files) - max_vis)))
            else: cur_idx = scroll_off = 0

            io_b = get_ram_budget_params(get_active_ram_mb(state["d_idx"]))["io_buf"]
            vs = [f for f in selected if not (state["ignore_event"] and is_event_file(f))]
            fmap = {fn: sz for fn, sz in files}
            if vs: cat_has_file, cat_notes, cat_exact, ctx_k = True, sum(quick_estimate_notes(s, fmap[s], io_b)[0] for s in vs if s in fmap), False, f"sel:{len(vs)}"
            elif files: cat_has_file = True; cat_notes, cat_exact = quick_estimate_notes(files[cur_idx][0], files[cur_idx][1], io_b); ctx_k = f"file:{files[cur_idx][0]}"
            else: cat_has_file, cat_notes, cat_exact, ctx_k = False, 0, False, "empty"

            bot.react_notes(cat_notes, cat_has_file, lang, ctx_key=ctx_k); bot.maybe_idle_tip(lang)
            if force_redraw: last_term[0] = 0; force_redraw = False
            draw_main_hud(w, h, files, cur_idx, scroll_off, selected, status_msg, status_kind, anim_tick=anim_tick, cat_notes=cat_notes, cat_exact=cat_exact, cat_has_file=cat_has_file)
            key = poll_key(0.10)
            if not key: anim_tick += 1; continue

            anim_tick += 1; files = get_json_list(); cur_fn = files[cur_idx][0] if files else None
            if key in ("QUIT", "ESC"): return "quit"
            elif key == "SWITCH_GUI":
                if TK_OK: state["ui_mode"] = "gui"; return "switch_gui"
                status_msg, status_kind = "Tkinter not available!", "err"
            elif key == "UP" and files: cur_idx = (cur_idx - 1) % len(files); status_msg, status_kind = f"{files[cur_idx][0]} ({fmt_size(files[cur_idx][1])})", "info"
            elif key == "DOWN" and files: cur_idx = (cur_idx + 1) % len(files); status_msg, status_kind = f"{files[cur_idx][0]} ({fmt_size(files[cur_idx][1])})", "info"
            elif key == "PGUP" and files: cur_idx = max(0, cur_idx - 10)
            elif key == "PGDN" and files: cur_idx = min(len(files) - 1, cur_idx + 10)
            elif key == "HOME" and files: cur_idx = 0
            elif key == "END" and files: cur_idx = len(files) - 1
            elif key == "SPACE" and cur_fn:
                if state["ignore_event"] and is_event_file(cur_fn): status_msg, status_kind = f"{cur_fn} ignored [E].", "warn"
                else:
                    if cur_fn in selected: selected.remove(cur_fn)
                    else: selected.add(cur_fn)
                    if cur_idx < len(files) - 1: cur_idx += 1
                    status_msg, status_kind = f"{tr(lang, 'selected')}: {len(selected)}", "ok"
            elif key == "ALL":
                avail = [fn for fn, _ in files if not (state["ignore_event"] and is_event_file(fn))]
                if avail and all(fn in selected for fn in avail): selected.clear()
                else: selected = set(avail)
                status_msg, status_kind = f"{tr(lang, 'selected')}: {len(selected)}", "ok"
            elif key == "ALL_NO_EVENT": selected = {fn for fn, _ in files if not is_event_file(fn)}; status_msg, status_kind = f"{tr(lang, 'selected')}: {len(selected)}", "ok"
            elif key == "LANG": state["lang"] = LANG_ORDER[(LANG_ORDER.index(state["lang"]) + 1) % len(LANG_ORDER)]; bot.push(tr(state["lang"], "bot_lang"), "cyan"); status_msg, status_kind = tr(state["lang"], "lang_sw", l=LANG_LABELS[state["lang"]]), "ok"
            elif key.startswith("PRESET_"):
                idx_p = int(key.split("_")[1]) - 1
                if 0 <= idx_p < len(PRESETS): state["p_idx"] = idx_p; status_msg, status_kind = get_preset_display(state)[0], "ok"
            elif key == "LEFT": state["p_idx"] = (state["p_idx"] - 1) % len(PRESETS); status_msg, status_kind = get_preset_display(state)[0], "ok"
            elif key == "RIGHT": state["p_idx"] = (state["p_idx"] + 1) % len(PRESETS); status_msg, status_kind = get_preset_display(state)[0], "ok"
            elif key == "ADAPTIVE": state["adaptive_spam"] = not state["adaptive_spam"]; status_msg, status_kind = f"{tr(lang, 'p_anti')}: {'ON' if state['adaptive_spam'] else 'OFF'}", "ok"
            elif key == "FINALE": state["protect_finale"] = not state["protect_finale"]; status_msg, status_kind = f"{tr(lang, 'p_fin')}: {'ON' if state['protect_finale'] else 'OFF'}", "info"
            elif key == "SUSTAIN": state["sus_mode"] = (state["sus_mode"] + 1) % 3; status_msg, status_kind = tr(lang, f"sus_{state['sus_mode']}"), "ok"
            elif key == "IGN_EVENT":
                state["ignore_event"] = not state["ignore_event"]
                if state["ignore_event"]: selected = {f for f in selected if not is_event_file(f)}
                status_msg, status_kind = f"{tr(lang, 'p_ign')}: {'ON' if state['ignore_event'] else 'OFF'}", "ok"
            elif key == "BAK": state["bak"] = not state["bak"]; status_msg, status_kind = f"{tr(lang, 'p_bak')}: {'ON' if state['bak'] else 'OFF'}", "ok"
            elif key == "RAM_NEXT": state["d_idx"] = (state["d_idx"] + 1) % len(RAM_PROFILES); status_msg, status_kind = get_active_ram_label(state["d_idx"]), "ok"
            elif key == "THEME": state["theme_idx"] = (state["theme_idx"] + 1) % len(THEMES); apply_theme(state["theme_idx"]); status_msg, status_kind = THEMES[state["theme_idx"]]["name"], "ok"
            elif key == "SAVE_PRESET":
                try: save_folder_preset(state); status_msg, status_kind = f"{PRESET_FILENAME} ({tr(lang, 'saved')})", "ok"
                except Exception as exc: status_msg, status_kind = str(exc), "err"
            elif key == "TEST":
                pc["disk_spd"] = run_disk_benchmark(); pc["gpu"] = detect_gpu(); pc["tot_ram"], pc["av_ram"], pc["load"] = get_ram_stats()
                status_msg, status_kind = f"{pc['gpu']} | {pc['disk_spd']:.0f} MB/s", "ok"
            elif key in ("CUSTOM", "MAX_NOTES", "GLOBAL_POOL", "RAM_CUSTOM", "INFO", "SCAN_ALL", "RESTORE", "DEL_BAK", "HELP"):
                _restore_console(); flush_keys()
                if key == "GLOBAL_POOL":
                    raw = input("\n  Global notes total (e.g. 15m, 17m, Enter=cancel): ").strip()
                    if raw:
                        try: global_cfg.update({"target_notes": max(100, int(round(parse_user_number(raw)))), "configured": True}); state["p_idx"] = 1; status_msg, status_kind = get_preset_display(state)[0], "ok"
                        except ValueError: status_msg, status_kind = "Invalid number.", "err"
                elif key in ("CUSTOM", "MAX_NOTES"):
                    raw = input("\n  Max notes in file (e.g. 35k, 3.3m, 3.5m) or % (e.g. 50%): ").strip()
                    if raw:
                        try:
                            if raw.endswith("%"): custom_cfg.update({"mode": "target_pct", "value": float(parse_user_number(raw)), "configured": True})
                            else: custom_cfg.update({"mode": "target_notes", "value": max(50, int(round(parse_user_number(raw)))), "configured": True})
                            state["p_idx"] = 7; status_msg, status_kind = get_preset_display(state)[0], "ok"
                        except ValueError: status_msg, status_kind = "Invalid number.", "err"
                elif key == "RAM_CUSTOM":
                    raw = input("\n  MB RAM (e.g. 700, 1024, 1.5g): ").strip()
                    if raw:
                        try: ram_custom_mb[0] = max(96, int(round(parse_user_number(raw, default_unit_g=True)))); state["d_idx"] = len(RAM_PROFILES) - 1; status_msg, status_kind = get_active_ram_label(state["d_idx"]), "ok"
                        except ValueError: status_msg, status_kind = "Invalid number.", "err"
                elif key == "INFO" and cur_fn:
                    rp = get_ram_budget_params(get_active_ram_mb(state["d_idx"])); sz = os.path.getsize(cur_fn); fmt = detect_fnf_format(cur_fn, rp["io_buf"])
                    info = smart_scan_structured(cur_fn, sz, fmt, rp, 0, False) if fmt in ("v_slice", "codename", "flat_notes") else smart_scan_section_notes(cur_fn, sz, rp, False, 0, 0, lambda *_: None, force_full_parse=True)
                    bot.react_notes(info["total_notes"], True, lang, ctx_key=f"cmd_i:{cur_fn}", force=True)
                    status_msg, status_kind = f"{cur_fn}: {info['total_notes']:,} {tr(lang, 'notes_w')} (sp:{info['sparse_notes']:,}, peak:{info['peak_nps']:,} NPS)", "ok"
                elif key == "SCAN_ALL":
                    q = [fn for fn, _ in files if (fn in selected or not selected) and not (state["ignore_event"] and is_event_file(fn))]
                    if q:
                        sc = scan_queue_core(q, get_ram_budget_params(get_active_ram_mb(state["d_idx"])), state["protect_finale"], state["sus_mode"], keep_cache=False)
                        tn = sum(x["total_notes"] for x in sc); bot.react_notes(tn, True, lang, ctx_key="cmd_sc", force=True); status_msg, status_kind = f"Scanned {len(sc)} files: {tn:,} {tr(lang, 'notes_w')}", "ok"
                elif key in ("RESTORE", "DEL_BAK"):
                    baks = [(fn, fn + ".bak") for fn, _ in files if os.path.exists(fn + ".bak")]; done = 0
                    for dst, bp in baks:
                        try:
                            if key == "RESTORE": shutil.copy2(bp, dst + ".rtmp"); safe_replace(dst + ".rtmp", dst)
                            else: os.remove(bp)
                            done += 1
                        except Exception: pass
                    status_msg, status_kind = f".bak {'restored' if key == 'RESTORE' else 'deleted'}: {done}", "ok"
                elif key == "HELP":
                    status_msg, status_kind = "Keys: [1..8] Presets, [D] Pool, [C] Custom, [G] AntiCrash, [L] Finale, [K] 9 Themes, [F] Lang, [Z] GUI", "info"
                force_redraw = True
            elif key == "ENTER":
                queue = [fn for fn, _ in files if fn in selected and not (state["ignore_event"] and is_event_file(fn))]
                if not queue and cur_fn:
                    if state["ignore_event"] and is_event_file(cur_fn): status_msg, status_kind = f"{cur_fn} ignored [E].", "warn"; continue
                    queue = [cur_fn]
                if not queue: continue
                ram_p, preset = get_ram_budget_params(get_active_ram_mb(state["d_idx"])), PRESETS[state["p_idx"]]
                tgt_map = pre_map = None
                if preset.get("global_pool"):
                    sc = scan_queue_core(queue, ram_p, state["protect_finale"], state["sus_mode"], keep_cache=True)
                    tgt_map = compute_global_allocation(sc, global_cfg["target_notes"], global_cfg["strategy"])["targets"]
                    pre_map = {it["fn"]: it for it in sc}
                stay, logs, el = cmd_process_queue(queue, preset, ram_p, tgt_map, pre_map)
                force_redraw = True
                if not stay: return "quit"
                tni, tno = sum(x[3] for x in logs), sum(x[4] for x in logs)
                status_msg, status_kind = f"{tni:,} -> {tno:,} {tr(lang, 'notes_w')} ({fmt_time(el)})", ("ok" if tni > tno else "warn")

    # ---------- ЗАПУСК И ЦИКЛ ПЕРЕКЛЮЧЕНИЯ GUI <-> CMD ----------

    state = {
        "ui_mode": ("cmd" if "--cmd" in sys.argv else ("gui" if (TK_OK or "--gui" in sys.argv) else "cmd")),
        "lang": "ru", "p_idx": 0, "d_idx": 0, "bak": True, "ignore_event": True,
        "protect_finale": False, "adaptive_spam": True, "sus_mode": 0, "theme_idx": 5,
    }
    apply_theme(state["theme_idx"])

    try:
        load_folder_preset(state)
        if "--cmd" in sys.argv: state["ui_mode"] = "cmd"
        elif "--gui" in sys.argv and TK_OK: state["ui_mode"] = "gui"

        tot_r, av_r, ld = get_ram_stats()
        pc = {
            "cpu": detect_cpu(), "threads": os.cpu_count() or 2, "gpu": "Detecting...",
            "tot_ram": tot_r, "av_ram": av_r, "load": ld,
            "disk_spd": 150.0, "verdict_short": f"{UI.GREEN}SSD/NVMe{UI.RESET}", "lazy_scan": True,
        }

        while True:
            nxt = run_gui_studio(state, pc) if (state["ui_mode"] == "gui" and TK_OK) else run_cmd_studio(state, pc)
            if nxt == "switch_cmd": state["ui_mode"] = "cmd"
            elif nxt == "switch_gui" and TK_OK: state["ui_mode"] = "gui"
            else: break
    finally:
        anim.shutdown()
        _set_console_visible(True)


if __name__ == "__main__":
    setup_console()
    try:
        run_studio()
    except KeyboardInterrupt:
        _restore_console()
        _safe_stdout("\n  Exit (Ctrl+C).\n")
    except BaseException as exc:
        _restore_console()
        _set_console_visible(True)
        if isinstance(exc, SystemExit):
            raise
        err_tb = traceback.format_exc()
        try:
            with open("otfc_error.log", "w", encoding="utf-8") as ef:
                ef.write(err_tb)
        except Exception:
            pass
        if os.name == "nt":
            try:
                ctypes.windll.user32.MessageBoxW(0, f"Ошибка запуска OTFC:\n\n{err_tb[:1500]}", "OTFC Error", 0x10)
            except Exception:
                pass
        _safe_stdout("\n  [CRITICAL ERROR OTFC]\n\n" + err_tb)
        wait_any_key("\n  Press any key to exit...")
    finally:
        _restore_console()