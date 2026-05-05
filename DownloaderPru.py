import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import os
import sys
import subprocess
import json
import re

# ── Auto-instalar dependencias ──────────────────────────────────────────────
def install_package(package):
    subprocess.check_call([sys.executable, "-m", "pip", "install", package, "-q"])

try:
    import yt_dlp
except ImportError:
    print("Instalando yt-dlp...")
    install_package("yt-dlp")
    import yt_dlp

try:
    import imageio_ffmpeg as ffmpeg
    FFMPEG_PATH = ffmpeg.get_ffmpeg_exe()
except ImportError:
    install_package("imageio-ffmpeg")
    import imageio_ffmpeg as ffmpeg
    FFMPEG_PATH = ffmpeg.get_ffmpeg_exe()

try:
    import mutagen
    from mutagen.id3 import (ID3, TIT2, TPE1, TALB, TDRC, TRCK, TCON,
                              APIC, USLT, SYLT, ID3NoHeaderError)
    from mutagen.mp3 import MP3
except ImportError:
    install_package("mutagen")
    from mutagen.id3 import (ID3, TIT2, TPE1, TALB, TDRC, TRCK, TCON,
                              APIC, USLT, SYLT, ID3NoHeaderError)
    from mutagen.mp3 import MP3

try:
    import syncedlyrics
    HAS_SYNCEDLYRICS = True
except ImportError:
    install_package("syncedlyrics")
    try:
        import syncedlyrics
        HAS_SYNCEDLYRICS = True
    except Exception:
        HAS_SYNCEDLYRICS = False

import urllib.request

# ── Redes sociales soportadas ───────────────────────────────────────────────
SUPPORTED_SITES = {
    "youtube.com": "YouTube",
    "youtu.be":    "YouTube",
    "tiktok.com":  "TikTok",
    "instagram.com":"Instagram",
    "twitter.com": "Twitter/X",
    "x.com":       "Twitter/X",
    "facebook.com":"Facebook",
    "fb.watch":    "Facebook",
    "twitch.tv":   "Twitch",
    "vimeo.com":   "Vimeo",
    "dailymotion.com":"Dailymotion",
    "reddit.com":  "Reddit",
    "bilibili.com":"Bilibili",
    "soundcloud.com":"SoundCloud",
}

def detect_site(url):
    for domain, name in SUPPORTED_SITES.items():
        if domain in url:
            return name
    return "Sitio compatible"

SITE_ICONS = {
    "YouTube":"🎬","TikTok":"🎵","Instagram":"📸","Twitter/X":"🐦",
    "Facebook":"👤","Twitch":"🎮","Vimeo":"🎥","Dailymotion":"▶",
    "Reddit":"🤖","Bilibili":"📺","SoundCloud":"🔊","Sitio compatible":"🌐",
}

STATUS_COLORS = {
    "⏳ En espera":   "#888888",
    "🔍 Obteniendo…":"#457B9D",
    "⬇ Descargando": "#2A9D8F",
    "✅ Completado":  "#2D6A4F",
    "❌ Error":       "#E63946",
    "⚠ Cancelado":   "#E9C46A",
}

# ═══════════════════════════════════════════════════════════════════════════
class MultiDownloader:
    def __init__(self, root):
        self.root = root
        self.root.title("Descargador Multired — YouTube · TikTok · Instagram · y más")
        self.root.geometry("920x880")
        self.root.resizable(True, True)
        self.root.minsize(760, 660)

        self.download_path  = os.path.expanduser("~/Downloads")
        self.info_data      = None
        self.formats_map    = {}
        self.cancel_flag    = threading.Event()
        self.finished_files = []

        # Cola
        self.queue          = []
        self.queue_cancel   = threading.Event()
        self._q_finished    = []

        self._build_ui()

    # ══════════════════════════════════════════════════════════════════════
    # UI PRINCIPAL
    # ══════════════════════════════════════════════════════════════════════
    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Accent.TButton", font=("Arial", 11, "bold"))
        style.configure("Title.TLabel",   font=("Arial", 18, "bold"), foreground="#E63946")
        style.configure("Queue.Treeview", rowheight=26, font=("Arial", 9))
        style.configure("Queue.Treeview.Heading", font=("Arial", 9, "bold"))

        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        main = ttk.Frame(self.root, padding="14")
        main.grid(row=0, column=0, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)

        ttk.Label(main, text="🌐  Descargador Multired",
                  style="Title.TLabel").grid(row=0, column=0, pady=(0, 6))

        self.nb = ttk.Notebook(main)
        self.nb.grid(row=1, column=0, sticky="nsew")

        tab1 = ttk.Frame(self.nb, padding="14")
        tab2 = ttk.Frame(self.nb, padding="14")
        self.nb.add(tab1, text="  ⬇  Descarga individual  ")
        self.nb.add(tab2, text="  📋  Cola de descargas  ")

        tab1.columnconfigure(0, weight=1)
        tab1.rowconfigure(7, weight=1)
        tab2.columnconfigure(0, weight=1)
        tab2.rowconfigure(1, weight=1)

        self._build_tab_single(tab1)
        self._build_tab_queue(tab2)

    # ── Pestaña 1 ─────────────────────────────────────────────────────────
    def _build_tab_single(self, tab):
        sites_text = "  ·  ".join(
            f"{SITE_ICONS.get(n,'▶')} {n}" for n in list(SUPPORTED_SITES.values())[:8]
        ) + "  ·  y más…"
        ttk.Label(tab, text=sites_text, foreground="gray",
                  font=("Arial", 8)).grid(row=0, column=0, pady=(0, 8))

        # URL
        url_frame = ttk.LabelFrame(tab, text="URL del video", padding="10")
        url_frame.grid(row=1, column=0, sticky="ew", pady=4)
        url_frame.columnconfigure(0, weight=1)

        self.url_var = tk.StringVar()
        self.url_var.trace_add("write", self._on_url_change)
        self.url_entry = ttk.Entry(url_frame, textvariable=self.url_var, font=("Arial", 11))
        self.url_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.site_label = ttk.Label(url_frame, text="", foreground="#457B9D",
                                    font=("Arial", 10, "bold"))
        self.site_label.grid(row=0, column=1)
        self.info_btn = ttk.Button(url_frame, text="🔍  Obtener info", command=self.get_info)
        self.info_btn.grid(row=1, column=0, columnspan=2, pady=(8, 0))

        # Info
        info_frame = ttk.LabelFrame(tab, text="Información del video", padding="10")
        info_frame.grid(row=2, column=0, sticky="ew", pady=6)
        info_frame.columnconfigure(1, weight=1)

        self.lbl_title    = ttk.Label(info_frame, text="Título:", foreground="gray")
        self.lbl_title.grid(row=0, column=0, sticky="w", columnspan=2)
        self.lbl_duration = ttk.Label(info_frame, text="Duración: —")
        self.lbl_duration.grid(row=1, column=0, sticky="w", padx=(0, 20))
        self.lbl_uploader = ttk.Label(info_frame, text="Autor: —")
        self.lbl_uploader.grid(row=1, column=1, sticky="w")

        # Opciones
        self._build_options_single(tab, row=3)

        # Ruta
        path_frame = ttk.LabelFrame(tab, text="Carpeta de destino", padding="10")
        path_frame.grid(row=4, column=0, sticky="ew", pady=4)
        path_frame.columnconfigure(0, weight=1)

        self.path_entry = ttk.Entry(path_frame)
        self.path_entry.insert(0, self.download_path)
        self.path_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ttk.Button(path_frame, text="📁 Explorar",
                   command=self._browse).grid(row=0, column=1)

        # Progreso
        prog_frame = ttk.Frame(tab)
        prog_frame.grid(row=5, column=0, sticky="ew", pady=10)
        prog_frame.columnconfigure(0, weight=1)

        self.progress = ttk.Progressbar(prog_frame, mode="determinate")
        self.progress.grid(row=0, column=0, sticky="ew")
        self.prog_label = ttk.Label(prog_frame, text="", foreground="#457B9D")
        self.prog_label.grid(row=1, column=0, sticky="w", pady=(4, 0))

        # Botones
        btn_frame = ttk.Frame(tab)
        btn_frame.grid(row=6, column=0, pady=6)

        self.dl_btn = ttk.Button(btn_frame, text="⬇  Descargar",
                                 command=self.start_download,
                                 state="disabled", style="Accent.TButton")
        self.dl_btn.grid(row=0, column=0, padx=6)
        self.cancel_btn = ttk.Button(btn_frame, text="✖  Cancelar",
                                     command=self._cancel, state="disabled")
        self.cancel_btn.grid(row=0, column=1, padx=6)

        # Log
        log_frame = ttk.LabelFrame(tab, text="Log", padding="6")
        log_frame.grid(row=7, column=0, sticky="nsew", pady=4)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log_text = tk.Text(log_frame, height=7, state="disabled",
                                font=("Courier", 9), bg="#1e1e2e", fg="#cdd6f4",
                                relief="flat", wrap="word")
        self.log_text.grid(row=0, column=0, sticky="nsew")
        ls = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        ls.grid(row=0, column=1, sticky="ns")
        self.log_text["yscrollcommand"] = ls.set

    def _build_options_single(self, parent, row):
        opt = ttk.LabelFrame(parent, text="Opciones de descarga", padding="10")
        opt.grid(row=row, column=0, sticky="ew", pady=4)
        opt.columnconfigure(1, weight=1)

        self.dl_type = tk.StringVar(value="video")
        ttk.Radiobutton(opt, text="🎬  Video con audio",
                        variable=self.dl_type, value="video",
                        command=self._toggle_quality).grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(opt, text="🔊  Solo audio (mp3)",
                        variable=self.dl_type, value="audio",
                        command=self._toggle_quality).grid(row=1, column=0, sticky="w")
        ttk.Radiobutton(opt, text="📸  Solo video sin audio",
                        variable=self.dl_type, value="videoonly",
                        command=self._toggle_quality).grid(row=2, column=0, sticky="w")

        ttk.Label(opt, text="Calidad:").grid(row=0, column=1, sticky="e", padx=(20, 4))
        self.quality_combo = ttk.Combobox(opt, state="disabled", width=32)
        self.quality_combo.grid(row=0, column=2, sticky="w")

        self.subs_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text="Descargar subtítulos (si disponibles)",
                        variable=self.subs_var).grid(
                            row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))

        ttk.Separator(opt, orient="horizontal").grid(
            row=4, column=0, columnspan=3, sticky="ew", pady=(10, 6))
        ttk.Label(opt, text="🎵 Metadata para audio (MP3):",
                  font=("Arial", 9, "bold")).grid(row=5, column=0, columnspan=3, sticky="w")

        self.meta_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Incrustar metadata (título, artista, álbum, año, género)",
                        variable=self.meta_var).grid(
                            row=6, column=0, columnspan=3, sticky="w", pady=(2, 0))

        self.lyrics_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Buscar e incrustar letra (sincronizada si disponible)",
                        variable=self.lyrics_var).grid(
                            row=7, column=0, columnspan=3, sticky="w")

        self.cover_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Incrustar portada/thumbnail como carátula del álbum",
                        variable=self.cover_var).grid(
                            row=8, column=0, columnspan=3, sticky="w")

    # ── Pestaña 2: Cola ───────────────────────────────────────────────────
    def _build_tab_queue(self, tab):

        # ── Agregar URL ───────────────────────────────────────────────────
        add_frame = ttk.LabelFrame(tab, text="Agregar a la cola", padding="10")
        add_frame.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        add_frame.columnconfigure(1, weight=1)

        ttk.Label(add_frame, text="URL:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.q_url_var   = tk.StringVar()
        self.q_url_entry = ttk.Entry(add_frame, textvariable=self.q_url_var, font=("Arial", 10))
        self.q_url_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        self.q_url_entry.bind("<Return>", lambda e: self._queue_add())
        ttk.Button(add_frame, text="➕ Agregar",
                   command=self._queue_add).grid(row=0, column=2)

        ttk.Label(add_frame, text="Tipo:").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.q_type_var = tk.StringVar(value="audio")
        qtype = ttk.Frame(add_frame)
        qtype.grid(row=1, column=1, sticky="w", pady=(8, 0))
        ttk.Radiobutton(qtype, text="🔊 Solo audio (mp3)",
                        variable=self.q_type_var, value="audio").grid(row=0, column=0, padx=(0, 12))
        ttk.Radiobutton(qtype, text="🎬 Video con audio",
                        variable=self.q_type_var, value="video").grid(row=0, column=1, padx=(0, 12))
        ttk.Radiobutton(qtype, text="📸 Solo video",
                        variable=self.q_type_var, value="videoonly").grid(row=0, column=2)

        ttk.Button(add_frame, text="📄 Importar .txt",
                   command=self._queue_import_txt).grid(row=1, column=2, pady=(8, 0))

        # ── Tabla ──────────────────────────────────────────────────────────
        tree_frame = ttk.Frame(tab)
        tree_frame.grid(row=1, column=0, sticky="nsew")
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)

        cols = ("#", "URL", "Título", "Tipo", "Estado")
        self.q_tree = ttk.Treeview(tree_frame, columns=cols, show="headings",
                                   style="Queue.Treeview", selectmode="extended")
        self.q_tree.heading("#",      text="#",      anchor="center")
        self.q_tree.heading("URL",    text="URL",    anchor="w")
        self.q_tree.heading("Título", text="Título", anchor="w")
        self.q_tree.heading("Tipo",   text="Tipo",   anchor="center")
        self.q_tree.heading("Estado", text="Estado", anchor="center")
        self.q_tree.column("#",      width=36,  stretch=False, anchor="center")
        self.q_tree.column("URL",    width=230, stretch=True,  anchor="w")
        self.q_tree.column("Título", width=230, stretch=True,  anchor="w")
        self.q_tree.column("Tipo",   width=110, stretch=False, anchor="center")
        self.q_tree.column("Estado", width=130, stretch=False, anchor="center")
        self.q_tree.grid(row=0, column=0, sticky="nsew")

        for status, color in STATUS_COLORS.items():
            self.q_tree.tag_configure(status, foreground=color)

        vsb = ttk.Scrollbar(tree_frame, orient="vertical",   command=self.q_tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.q_tree.xview)
        self.q_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        # ── Controles de tabla ─────────────────────────────────────────────
        ctrl = ttk.Frame(tab)
        ctrl.grid(row=2, column=0, sticky="ew", pady=(6, 2))

        ttk.Button(ctrl, text="🗑 Eliminar seleccionados",
                   command=self._queue_remove).grid(row=0, column=0, padx=4)
        ttk.Button(ctrl, text="🧹 Limpiar completados",
                   command=self._queue_clear_done).grid(row=0, column=1, padx=4)
        ttk.Button(ctrl, text="⬆ Subir",
                   command=lambda: self._queue_move(-1)).grid(row=0, column=2, padx=4)
        ttk.Button(ctrl, text="⬇ Bajar",
                   command=lambda: self._queue_move(1)).grid(row=0, column=3, padx=4)

        # ── Carpeta destino cola ───────────────────────────────────────────
        qpath = ttk.LabelFrame(tab, text="Carpeta de destino", padding="8")
        qpath.grid(row=3, column=0, sticky="ew", pady=4)
        qpath.columnconfigure(0, weight=1)

        self.q_path_entry = ttk.Entry(qpath)
        self.q_path_entry.insert(0, self.download_path)
        self.q_path_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ttk.Button(qpath, text="📁 Explorar",
                   command=self._browse_queue).grid(row=0, column=1)

        # ── Metadata cola ──────────────────────────────────────────────────
        qmeta = ttk.LabelFrame(tab, text="🎵 Metadata (aplica al modo Audio MP3)", padding="8")
        qmeta.grid(row=4, column=0, sticky="ew", pady=4)

        self.q_meta_var   = tk.BooleanVar(value=True)
        self.q_lyrics_var = tk.BooleanVar(value=True)
        self.q_cover_var  = tk.BooleanVar(value=True)
        ttk.Checkbutton(qmeta, text="Incrustar metadata",
                        variable=self.q_meta_var).grid(row=0, column=0, padx=10)
        ttk.Checkbutton(qmeta, text="Buscar letra",
                        variable=self.q_lyrics_var).grid(row=0, column=1, padx=10)
        ttk.Checkbutton(qmeta, text="Incrustar portada",
                        variable=self.q_cover_var).grid(row=0, column=2, padx=10)

        # ── Progreso cola ──────────────────────────────────────────────────
        qprog = ttk.Frame(tab)
        qprog.grid(row=5, column=0, sticky="ew", pady=6)
        qprog.columnconfigure(0, weight=1)

        self.q_progress  = ttk.Progressbar(qprog, mode="determinate")
        self.q_progress.grid(row=0, column=0, sticky="ew")
        self.q_prog_label = ttk.Label(qprog, text="", foreground="#457B9D")
        self.q_prog_label.grid(row=1, column=0, sticky="w", pady=(3, 0))

        # ── Botones iniciar/detener ────────────────────────────────────────
        qbtn = ttk.Frame(tab)
        qbtn.grid(row=6, column=0, pady=6)

        self.q_start_btn = ttk.Button(qbtn, text="▶  Descargar toda la cola",
                                      command=self._queue_start,
                                      style="Accent.TButton")
        self.q_start_btn.grid(row=0, column=0, padx=8)
        self.q_cancel_btn = ttk.Button(qbtn, text="✖  Detener cola",
                                       command=self._queue_cancel, state="disabled")
        self.q_cancel_btn.grid(row=0, column=1, padx=8)

        # ── Log cola ───────────────────────────────────────────────────────
        qlog_frame = ttk.LabelFrame(tab, text="Log de cola", padding="6")
        qlog_frame.grid(row=7, column=0, sticky="nsew", pady=4)
        qlog_frame.columnconfigure(0, weight=1)
        qlog_frame.rowconfigure(0, weight=1)
        tab.rowconfigure(7, weight=1)

        self.q_log = tk.Text(qlog_frame, height=6, state="disabled",
                             font=("Courier", 9), bg="#1e1e2e", fg="#cdd6f4",
                             relief="flat", wrap="word")
        self.q_log.grid(row=0, column=0, sticky="nsew")
        qls = ttk.Scrollbar(qlog_frame, command=self.q_log.yview)
        qls.grid(row=0, column=1, sticky="ns")
        self.q_log["yscrollcommand"] = qls.set

    # ══════════════════════════════════════════════════════════════════════
    # HELPERS
    # ══════════════════════════════════════════════════════════════════════
    def _log(self, msg):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", msg + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")
        self.root.update_idletasks()

    def _qlog(self, msg):
        self.q_log.configure(state="normal")
        self.q_log.insert("end", msg + "\n")
        self.q_log.see("end")
        self.q_log.configure(state="disabled")
        self.root.update_idletasks()

    def _set_progress(self, pct, label=""):
        self.progress["value"] = pct
        self.prog_label.configure(text=label)
        self.root.update_idletasks()

    def _set_q_progress(self, pct, label=""):
        self.q_progress["value"] = pct
        self.q_prog_label.configure(text=label)
        self.root.update_idletasks()

    def _on_url_change(self, *_):
        url  = self.url_var.get().strip()
        site = detect_site(url) if url else ""
        icon = SITE_ICONS.get(site, "")
        self.site_label.configure(text=f"{icon} {site}" if site else "")

    def _toggle_quality(self):
        if self.dl_type.get() == "video" and self.info_data:
            self.quality_combo.configure(state="readonly")
        else:
            self.quality_combo.configure(state="disabled")

    def _browse(self):
        folder = filedialog.askdirectory()
        if folder:
            self.download_path = folder
            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, folder)

    def _browse_queue(self):
        folder = filedialog.askdirectory()
        if folder:
            self.q_path_entry.delete(0, "end")
            self.q_path_entry.insert(0, folder)

    def _cancel(self):
        self.cancel_flag.set()
        self._log("⚠ Cancelando descarga…")

    # ══════════════════════════════════════════════════════════════════════
    # COLA — operaciones sobre la tabla
    # ══════════════════════════════════════════════════════════════════════
    def _queue_add(self):
        url = self.q_url_var.get().strip()
        if not url:
            return
        dl_type = self.q_type_var.get()
        type_labels = {"audio": "🔊 Audio", "video": "🎬 Video", "videoonly": "📸 Solo vid."}
        item = {"url": url, "title": "—", "status": "⏳ En espera", "type": dl_type}
        self.queue.append(item)
        idx = len(self.queue)
        iid = self.q_tree.insert("", "end",
                                 values=(idx, url, "—", type_labels.get(dl_type, ""), "⏳ En espera"),
                                 tags=("⏳ En espera",))
        item["iid"] = iid
        self.q_url_var.set("")
        self.q_url_entry.focus()
        self._qlog(f"➕ [{idx}] {url}")

    def _queue_import_txt(self):
        path = filedialog.askopenfilename(
            title="Importar URLs desde archivo",
            filetypes=[("Archivos de texto", "*.txt"), ("Todos", "*.*")]
        )
        if not path:
            return
        count = 0
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                url = line.strip()
                if url and url.startswith("http"):
                    self.q_url_var.set(url)
                    self._queue_add()
                    count += 1
        self.q_url_var.set("")
        self._qlog(f"📄 Importadas {count} URLs desde '{os.path.basename(path)}'")

    def _queue_remove(self):
        for iid in self.q_tree.selection():
            self.q_tree.delete(iid)
            self.queue = [i for i in self.queue if i.get("iid") != iid]
        self._renumber_queue()

    def _queue_clear_done(self):
        done_statuses = {"✅ Completado", "❌ Error", "⚠ Cancelado"}
        to_del = [i for i in self.queue if i["status"] in done_statuses]
        for item in to_del:
            try:
                self.q_tree.delete(item["iid"])
            except Exception:
                pass
        self.queue = [i for i in self.queue if i not in to_del]
        self._renumber_queue()

    def _queue_move(self, direction):
        selected  = self.q_tree.selection()
        if not selected:
            return
        children = list(self.q_tree.get_children())
        indices  = sorted([children.index(iid) for iid in selected if iid in children],
                          reverse=(direction == 1))
        for idx in indices:
            new_idx = idx + direction
            if 0 <= new_idx < len(children):
                self.q_tree.move(children[idx], "", new_idx)
                children[idx], children[new_idx] = children[new_idx], children[idx]
        iid_map  = {i["iid"]: i for i in self.queue}
        self.queue = [iid_map[iid] for iid in self.q_tree.get_children() if iid in iid_map]
        self._renumber_queue()

    def _renumber_queue(self):
        for idx, iid in enumerate(self.q_tree.get_children(), 1):
            vals = list(self.q_tree.item(iid, "values"))
            vals[0] = idx
            self.q_tree.item(iid, values=vals)

    def _queue_set_status(self, item, status):
        item["status"] = status
        vals = list(self.q_tree.item(item["iid"], "values"))
        vals[4] = status
        if item.get("title") and item["title"] != "—":
            vals[2] = item["title"]
        self.q_tree.item(item["iid"], values=vals, tags=(status,))
        self.root.update_idletasks()

    # ══════════════════════════════════════════════════════════════════════
    # COLA — descarga en lote
    # ══════════════════════════════════════════════════════════════════════
    def _queue_start(self):
        pending = [i for i in self.queue if i["status"] == "⏳ En espera"]
        if not pending:
            messagebox.showinfo("Cola vacía", "No hay ítems en espera.\nAgrega URLs primero.")
            return
        self.queue_cancel.clear()
        self.q_start_btn.configure(state="disabled")
        self.q_cancel_btn.configure(state="normal")
        dest = self.q_path_entry.get() or self.download_path
        threading.Thread(target=self._queue_thread, args=(pending, dest), daemon=True).start()

    def _queue_cancel(self):
        self.queue_cancel.set()
        self._qlog("⚠ Deteniendo cola después del ítem actual…")

    def _queue_thread(self, items, dest):
        total = len(items)
        self._qlog(f"\n▶ Cola iniciada: {total} ítem(s)")

        for idx, item in enumerate(items, 1):
            if self.queue_cancel.is_set():
                self._queue_set_status(item, "⚠ Cancelado")
                continue

            self._set_q_progress((idx - 1) / total * 100, f"[{idx}/{total}] Preparando…")
            self._queue_set_status(item, "🔍 Obteniendo…")
            self._qlog(f"\n[{idx}/{total}] {item['url']}")

            try:
                # Obtener info
                with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True,
                                       "skip_download": True,
                                       "ffmpeg_location": FFMPEG_PATH}) as ydl:
                    info = ydl.extract_info(item["url"], download=False)

                title = info.get("title", "Sin título")
                item["title"] = title
                self._qlog(f"   📌 {title}")
                self._queue_set_status(item, "⬇ Descargando")

                # Formato
                dl_type = item["type"]
                if dl_type == "audio":
                    fmt = "bestaudio/best"
                    pps = [{"key": "FFmpegExtractAudio",
                            "preferredcodec": "mp3", "preferredquality": "192"}]
                elif dl_type == "videoonly":
                    fmt = "bestvideo/best"
                    pps = []
                else:
                    fmt = "bestvideo+bestaudio/best"
                    pps = [{"key": "FFmpegVideoConvertor", "preferedformat": "mp4"}]

                self._q_finished = []

                # Closures capturan valores correctamente
                def make_hooks(it, ix, tot):
                    def progress_hook(d):
                        if self.queue_cancel.is_set():
                            raise yt_dlp.utils.DownloadError("Cancelado")
                        if d.get("status") == "downloading":
                            tb = d.get("total_bytes") or d.get("total_bytes_estimate", 0)
                            db = d.get("downloaded_bytes", 0)
                            pct_i   = (db / tb * 100) if tb else 0
                            overall = ((ix - 1) + pct_i / 100) / tot * 100
                            spd     = d.get("speed") or 0
                            spd_s   = (f"{spd/1024:.0f} KB/s" if spd < 1_048_576
                                       else f"{spd/1_048_576:.1f} MB/s")
                            self._set_q_progress(
                                overall,
                                f"[{ix}/{tot}] {it['title'][:35]}… {pct_i:.0f}%  {spd_s}")
                        elif d.get("status") == "finished":
                            fn = d.get("filename", "")
                            if fn:
                                self._q_finished.append(fn)
                                self._qlog(f"   ✔ {os.path.basename(fn)}")

                    def pp_hook(d):
                        if d.get("status") == "finished":
                            fp = (d.get("info_dict", {}).get("filepath") or
                                  d.get("filepath", ""))
                            if fp and fp not in self._q_finished:
                                self._q_finished.append(fp)

                    return progress_hook, pp_hook

                ph, pph = make_hooks(item, idx, total)

                ydl_opts = {
                    "format": fmt,
                    "outtmpl": os.path.join(dest, "%(title)s.%(ext)s"),
                    "ffmpeg_location": FFMPEG_PATH,
                    "postprocessors": pps,
                    "merge_output_format": "mp4",
                    "progress_hooks": [ph],
                    "postprocessor_hooks": [pph],
                    "quiet": True,
                    "no_warnings": True,
                    "writethumbnail": True,        # ← necesario para EmbedThumbnail
                }

                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([item["url"]])

                # Metadata
                if dl_type == "audio":
                    mp3s = [f for f in self._q_finished if f.endswith(".mp3")]
                    if not mp3s:
                        for fn in os.listdir(dest):
                            if fn.endswith(".mp3"):
                                mp3s.append(os.path.join(dest, fn))
                                break
                    for mp3_path in mp3s:
                        if os.path.exists(mp3_path):
                            self._embed_metadata_core(
                                mp3_path, info,
                                do_meta=self.q_meta_var.get(),
                                do_lyrics=self.q_lyrics_var.get(),
                                do_cover=self.q_cover_var.get(),
                                log_fn=self._qlog
                            )

                self._queue_set_status(item, "✅ Completado")
                self._qlog("   ✅ Completado")

            except Exception as e:
                if self.queue_cancel.is_set():
                    self._queue_set_status(item, "⚠ Cancelado")
                else:
                    self._queue_set_status(item, "❌ Error")
                    self._qlog(f"   ❌ {e}")

        self._set_q_progress(100, "✅ Cola finalizada")
        self._qlog("\n🏁 Cola finalizada")
        self.q_start_btn.configure(state="normal")
        self.q_cancel_btn.configure(state="disabled")

        completed = sum(1 for i in items if i["status"] == "✅ Completado")
        errors    = sum(1 for i in items if i["status"] == "❌ Error")
        messagebox.showinfo("Cola finalizada",
                            f"✅ Completados: {completed}\n❌ Errores: {errors}"
                            f"\n\nGuardado en:\n{dest}")

    # ══════════════════════════════════════════════════════════════════════
    # DESCARGA INDIVIDUAL
    # ══════════════════════════════════════════════════════════════════════
    def get_info(self):
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("Advertencia", "Por favor ingresa una URL.")
            return

        self.info_btn.configure(state="disabled")
        self.dl_btn.configure(state="disabled")
        self.quality_combo.set("")
        self.quality_combo["values"] = []
        self._set_progress(0, "Obteniendo información…")
        self._log(f"\n🔍 Consultando: {url}")

        def fetch():
            try:
                ydl_opts = {"quiet": True, "no_warnings": True,
                            "skip_download": True, "ffmpeg_location": FFMPEG_PATH}
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=False)

                self.info_data = info
                title    = info.get("title", "Sin título")
                duration = info.get("duration", 0) or 0
                uploader = info.get("uploader") or info.get("channel") or "—"
                dur_str  = f"{duration//60}:{duration%60:02d}" if duration else "—"

                self.lbl_title.configure(text=f"Título: {title}", foreground="black")
                self.lbl_duration.configure(text=f"Duración: {dur_str}")
                self.lbl_uploader.configure(text=f"Autor: {uploader}")

                formats       = info.get("formats", [])
                video_formats = {}
                for f in formats:
                    vcodec = f.get("vcodec", "none")
                    acodec = f.get("acodec", "none")
                    res    = f.get("resolution") or f.get("height", "?")
                    fps    = f.get("fps") or ""
                    fid    = f.get("format_id", "")
                    ext    = f.get("ext", "")
                    if vcodec not in (None, "none"):
                        has_audio = acodec not in (None, "none")
                        fps_str   = f" {fps}fps" if fps else ""
                        audio_str = " +audio" if has_audio else " (sin audio)"
                        label     = f"{res}{fps_str} [{ext}]{audio_str}"
                        if label not in video_formats:
                            video_formats[label] = fid

                best = "🏆 Mejor calidad automática (recomendado)"
                self.formats_map = {best: "bestvideo+bestaudio/best"}
                self.formats_map.update(video_formats)
                self.quality_combo["values"] = list(self.formats_map.keys())
                self.quality_combo.current(0)
                if self.dl_type.get() == "video":
                    self.quality_combo.configure(state="readonly")

                self.dl_btn.configure(state="normal")
                self._set_progress(0, "✅ Información obtenida")
                self._log(f"✅ {title}")
                self._log(f"   Duración: {dur_str}  |  Autor: {uploader}")
                self._log(f"   {len(video_formats)} formatos disponibles")

            except Exception as e:
                self._log(f"❌ Error: {e}")
                messagebox.showerror("Error", f"No se pudo obtener información:\n{e}")
                self._set_progress(0, "")
            finally:
                self.info_btn.configure(state="normal")

        threading.Thread(target=fetch, daemon=True).start()

    def start_download(self):
        if not self.info_data:
            messagebox.showwarning("Advertencia", "Primero obtén la información del video.")
            return
        self.cancel_flag.clear()
        self.dl_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.info_btn.configure(state="disabled")
        dest = self.path_entry.get() or self.download_path
        threading.Thread(target=self._download_thread, args=(dest,), daemon=True).start()

    def _download_thread(self, dest):
        url     = self.url_var.get().strip()
        dl_type = self.dl_type.get()

        try:
            if dl_type == "audio":
                fmt = "bestaudio/best"
                pps = [{"key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3", "preferredquality": "192"}]
                self._log("\n🔊 Iniciando descarga de audio…")
            elif dl_type == "videoonly":
                fmt = "bestvideo/best"
                pps = []
                self._log("\n🎬 Iniciando descarga de video (sin audio)…")
            else:
                sel = self.quality_combo.get()
                fmt = self.formats_map.get(sel, "bestvideo+bestaudio/best")
                pps = [{"key": "FFmpegVideoConvertor", "preferedformat": "mp4"}]
                self._log(f"\n🎬 Iniciando descarga: {sel}")

            if self.subs_var.get():
                pps.append({"key": "FFmpegEmbedSubtitle"})

            self.finished_files = []

            ydl_opts = {
                "format": fmt,
                "outtmpl": os.path.join(dest, "%(title)s.%(ext)s"),
                "ffmpeg_location": FFMPEG_PATH,
                "postprocessors": pps,
                "merge_output_format": "mp4",
                "writesubtitles": self.subs_var.get(),
                "subtitleslangs": ["es", "en"],
                "progress_hooks": [self._progress_hook],
                "postprocessor_hooks": [self._postprocessor_hook],
                "quiet": True,
                "no_warnings": True,
            }

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])

            if dl_type == "audio" and (self.meta_var.get() or
                                       self.lyrics_var.get() or
                                       self.cover_var.get()):
                mp3s = [f for f in self.finished_files if f.endswith(".mp3")]
                if not mp3s:
                    for fn in os.listdir(dest):
                        if fn.endswith(".mp3"):
                            mp3s.append(os.path.join(dest, fn))
                            break
                for mp3_path in mp3s:
                    if os.path.exists(mp3_path):
                        self._embed_metadata_core(
                            mp3_path, self.info_data,
                            do_meta=self.meta_var.get(),
                            do_lyrics=self.lyrics_var.get(),
                            do_cover=self.cover_var.get(),
                            log_fn=self._log
                        )

            if self.cancel_flag.is_set():
                self._log("⚠ Descarga cancelada.")
                self._set_progress(0, "Cancelado")
            else:
                self._set_progress(100, "✅ Descarga completada")
                self._log(f"✅ Guardado en: {dest}")
                messagebox.showinfo("Éxito", f"Descarga completada.\nGuardado en:\n{dest}")

        except Exception as e:
            if not self.cancel_flag.is_set():
                self._log(f"❌ Error: {e}")
                messagebox.showerror("Error", f"Error durante la descarga:\n{e}")
        finally:
            self.dl_btn.configure(state="normal")
            self.cancel_btn.configure(state="disabled")
            self.info_btn.configure(state="normal")

    # ══════════════════════════════════════════════════════════════════════
    # METADATA CORE
    # ══════════════════════════════════════════════════════════════════════
    def _embed_metadata_core(self, mp3_path, info, do_meta, do_lyrics, do_cover, log_fn):
        try:
            log_fn("   🏷  Escribiendo metadata…")
            try:
                tags = ID3(mp3_path)
            except ID3NoHeaderError:
                tags = ID3()

            title  = info.get("title", "")
            artist = info.get("artist") or info.get("uploader") or info.get("channel") or ""
            album  = info.get("album") or info.get("playlist") or info.get("uploader") or ""
            year   = str(info.get("release_year") or info.get("upload_date", "")[:4] or "")
            track  = str(info.get("playlist_index") or "")
            genre  = info.get("genre") or ""

            if do_meta:
                if title:  tags["TIT2"] = TIT2(encoding=3, text=title)
                if artist: tags["TPE1"] = TPE1(encoding=3, text=artist)
                if album:  tags["TALB"] = TALB(encoding=3, text=album)
                if year:   tags["TDRC"] = TDRC(encoding=3, text=year)
                if track:  tags["TRCK"] = TRCK(encoding=3, text=track)
                if genre:  tags["TCON"] = TCON(encoding=3, text=genre)
                log_fn(f"   ✔ {title} | {artist} | {year}")

            if do_cover:
                thumb_url = (info.get("thumbnail") or
                             (info.get("thumbnails") or [{}])[-1].get("url"))
                if thumb_url:
                    try:
                        log_fn("   🖼  Descargando portada…")
                        with urllib.request.urlopen(thumb_url, timeout=10) as resp:
                            img_data = resp.read()
                        mime = ("image/jpeg"
                                if thumb_url.lower().endswith((".jpg", ".jpeg"))
                                else "image/png")
                        tags["APIC"] = APIC(encoding=3, mime=mime, type=3,
                                            desc="Cover", data=img_data)
                        log_fn("   ✔ Portada incrustada")
                    except Exception as e:
                        log_fn(f"   ⚠ Portada: {e}")

            if do_lyrics:
                lrc_text = None
                if HAS_SYNCEDLYRICS:
                    try:
                        q = f"{artist} {title}".strip()
                        log_fn(f"   🔍 Buscando letra: {q}")
                        lrc_text = syncedlyrics.get_lyrics(q)
                    except Exception as e:
                        log_fn(f"   ⚠ syncedlyrics: {e}")

                if lrc_text:
                    sylt_lines, plain_lines = [], []
                    for line in lrc_text.splitlines():
                        m = re.match(r'\[(\d+):(\d+\.\d+)\](.*)', line)
                        if m:
                            mins = int(m.group(1))
                            secs = float(m.group(2))
                            text = m.group(3).strip()
                            ms   = int((mins * 60 + secs) * 1000)
                            if text:
                                sylt_lines.append((text, ms))
                                plain_lines.append(text)
                    if sylt_lines:
                        tags["SYLT"] = SYLT(encoding=3, lang="spa", format=2,
                                            type=1, text=sylt_lines)
                        tags["USLT"] = USLT(encoding=3, lang="spa", desc="Lyrics",
                                            text="\n".join(plain_lines))
                        log_fn(f"   ✔ Letra sincronizada ({len(sylt_lines)} líneas)")
                    else:
                        tags["USLT"] = USLT(encoding=3, lang="spa", desc="Lyrics",
                                            text=lrc_text)
                        log_fn("   ✔ Letra (texto plano) incrustada")
                else:
                    log_fn("   ℹ No se encontró letra")

            tags.save(mp3_path, v2_version=3)
            log_fn("   ✅ Metadata guardada")

        except Exception as e:
            log_fn(f"   ⚠ Error metadata: {e}")

    # ══════════════════════════════════════════════════════════════════════
    # HOOKS
    # ══════════════════════════════════════════════════════════════════════
    def _postprocessor_hook(self, d):
        if d.get("status") == "finished":
            fname = (d.get("info_dict", {}).get("filepath") or d.get("filepath", ""))
            if fname and fname not in self.finished_files:
                self.finished_files.append(fname)

    def _progress_hook(self, d):
        if self.cancel_flag.is_set():
            raise yt_dlp.utils.DownloadError("Cancelado por el usuario")
        status = d.get("status", "")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate", 0)
            done  = d.get("downloaded_bytes", 0)
            spd   = d.get("speed") or 0
            eta   = d.get("eta") or 0
            pct   = (done / total * 100) if total else 0
            spd_s = (f"{spd/1024:.0f} KB/s" if spd < 1_048_576
                     else f"{spd/1_048_576:.1f} MB/s")
            eta_s = f"ETA {eta}s" if eta else ""
            self._set_progress(pct, f"Descargando… {pct:.1f}%  {spd_s}  {eta_s}")
        elif status == "finished":
            self._set_progress(90, "Procesando archivo…")
            fname = d.get("filename", "")
            self._log(f"   ✔ Descargado: {os.path.basename(fname)}")


# ══════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    root = tk.Tk()
    app  = MultiDownloader(root)
    root.mainloop()