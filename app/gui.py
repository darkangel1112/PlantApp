import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import logging
from app.pipeline import Pipeline
from app.config import DEFAULT_TARGET_DIR

logger = logging.getLogger(__name__)

class GUIHandler(logging.Handler):
    def __init__(self, text_widget):
        super().__init__()
        self.text_widget = text_widget

    def emit(self, record):
        msg = self.format(record)
        def append():
            self.text_widget.configure(state='normal')
            self.text_widget.insert(tk.END, msg + '\n')
            self.text_widget.see(tk.END)
            self.text_widget.configure(state='disabled')
        self.text_widget.after(0, append)

class PlantMirrorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("NÉBIH Növényvédőszer Offline Tükör")
        self.root.geometry("820x640")

        self.target_dir      = tk.StringVar(value=DEFAULT_TARGET_DIR)
        self.max_pages_var   = tk.StringVar(value="1")   # 1 listaoldal
        self.max_variants_var = tk.StringVar(value="3")  # 3 variáns
        self.max_pdfs_var    = tk.StringVar(value="5")   # 5 PDF

        self.is_running  = False
        self.stop_event  = threading.Event()

        self._build_ui()
        self._setup_gui_logger()

    # ------------------------------------------------------------------
    def _build_ui(self):
        # ── Fő keret ──────────────────────────────────────────────────
        top_frame = ttk.Frame(self.root, padding=10)
        top_frame.pack(fill=tk.X)

        # Célkönyvtár
        ttk.Label(top_frame, text="Célkönyvtár:").grid(
            row=0, column=0, sticky=tk.W, pady=4)
        ttk.Entry(top_frame, textvariable=self.target_dir, width=58).grid(
            row=0, column=1, columnspan=3, padx=5, pady=4, sticky=tk.W)
        ttk.Button(top_frame, text="Tallózás…", command=self._browse).grid(
            row=0, column=4, pady=4)

        # ── Tesztlimitek ──────────────────────────────────────────────
        lim_frame = ttk.LabelFrame(self.root, text="Tesztlimitek  (üresen = korlátlan)", padding=8)
        lim_frame.pack(fill=tk.X, padx=10, pady=(0, 4))

        # Max. lista oldal
        ttk.Label(lim_frame, text="Max. lista oldal:").grid(
            row=0, column=0, sticky=tk.W, padx=4, pady=3)
        ttk.Entry(lim_frame, textvariable=self.max_pages_var, width=7).grid(
            row=0, column=1, sticky=tk.W, padx=4, pady=3)
        ttk.Label(lim_frame, text="Max. variáns (popup):").grid(
            row=0, column=2, sticky=tk.W, padx=(16, 4), pady=3)
        ttk.Entry(lim_frame, textvariable=self.max_variants_var, width=7).grid(
            row=0, column=3, sticky=tk.W, padx=4, pady=3)
        ttk.Label(lim_frame, text="Max. PDF:").grid(
            row=0, column=4, sticky=tk.W, padx=(16, 4), pady=3)
        ttk.Entry(lim_frame, textvariable=self.max_pdfs_var, width=7).grid(
            row=0, column=5, sticky=tk.W, padx=4, pady=3)

        # ── Vezérlőgombok ─────────────────────────────────────────────
        ctrl_frame = ttk.Frame(self.root, padding=(10, 4))
        ctrl_frame.pack(fill=tk.X)

        self.btn_full = ttk.Button(
            ctrl_frame, text="Teljes letöltés / Frissítés", command=self._run_full)
        self.btn_full.pack(side=tk.LEFT, padx=5)

        self.btn_resume = ttk.Button(
            ctrl_frame, text="Folytatás (Resume)", command=self._run_resume)
        self.btn_resume.pack(side=tk.LEFT, padx=5)

        self.btn_retry = ttk.Button(
            ctrl_frame, text="Hibás elemek újrapróbálása", command=self._run_retry)
        self.btn_retry.pack(side=tk.LEFT, padx=5)

        self.btn_cancel = ttk.Button(
            ctrl_frame, text="Megszakítás", command=self._cancel, state=tk.DISABLED)
        self.btn_cancel.pack(side=tk.RIGHT, padx=5)

        # ── Állapotsor + Napló ─────────────────────────────────────────
        self.status_var = tk.StringVar(value="Készen áll.")
        ttk.Label(
            self.root, textvariable=self.status_var,
            padding=(10, 6), font=('Helvetica', 10, 'bold')
        ).pack(fill=tk.X)

        log_frame = ttk.LabelFrame(self.root, text="Napló", padding=5)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        self.txt_log = tk.Text(log_frame, state='disabled', wrap='word')
        self.txt_log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar = ttk.Scrollbar(log_frame, command=self.txt_log.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.txt_log.config(yscrollcommand=scrollbar.set)

    # ------------------------------------------------------------------
    def _setup_gui_logger(self):
        gui_handler = GUIHandler(self.txt_log)
        gui_handler.setLevel(logging.INFO)
        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        gui_handler.setFormatter(formatter)
        logging.getLogger().addHandler(gui_handler)

    def _browse(self):
        d = filedialog.askdirectory(initialdir=self.target_dir.get())
        if d:
            self.target_dir.set(d)

    # ------------------------------------------------------------------
    def _parse_optional_int(self, value: str):
        """Stringből opcionális pozitív egész. Ha üres vagy <=0, None."""
        value = value.strip()
        if not value:
            return None
        try:
            n = int(value)
            return n if n > 0 else None
        except ValueError:
            return None

    def _get_limits(self):
        return (
            self._parse_optional_int(self.max_pages_var.get()),
            self._parse_optional_int(self.max_variants_var.get()),
            self._parse_optional_int(self.max_pdfs_var.get()),
        )

    # ------------------------------------------------------------------
    def _set_running_state(self, running: bool):
        self.is_running = running
        normal = tk.NORMAL if not running else tk.DISABLED
        self.btn_full.config(state=normal)
        self.btn_resume.config(state=normal)
        self.btn_retry.config(state=normal)
        self.btn_cancel.config(state=tk.NORMAL if running else tk.DISABLED)

    def _update_status(self, text):
        self.root.after(0, lambda: self.status_var.set(text))

    # ------------------------------------------------------------------
    def _run_worker(self, mode):
        self.stop_event.clear()
        max_pages, max_variants, max_pdfs = self._get_limits()

        try:
            pipe = Pipeline(self.target_dir.get())
            if mode == 'full':
                pipe.run_all(
                    max_pages=max_pages,
                    max_variants=max_variants,
                    max_pdfs=max_pdfs,
                    update_progress_cb=self._update_status,
                    stop_event=self.stop_event,
                )
            elif mode == 'resume':
                pipe.resume_interrupted(
                    max_variants=max_variants,
                    max_pdfs=max_pdfs,
                    update_progress_cb=self._update_status,
                    stop_event=self.stop_event,
                )
            elif mode == 'retry':
                pipe.retry_failed(
                    max_variants=max_variants,
                    max_pdfs=max_pdfs,
                    update_progress_cb=self._update_status,
                    stop_event=self.stop_event,
                )
        except Exception as e:
            logger.error(f"Hiba a GUI workerben: {e}")
            messagebox.showerror("Hiba", str(e))
        finally:
            self._update_status(
                "Folyamat leállt." if self.stop_event.is_set() else "Készen áll."
            )
            self.root.after(0, lambda: self._set_running_state(False))

    def _start_thread(self, mode):
        if self.is_running:
            return
        self._set_running_state(True)
        self.txt_log.configure(state='normal')
        self.txt_log.delete(1.0, tk.END)
        self.txt_log.configure(state='disabled')
        threading.Thread(target=self._run_worker, args=(mode,), daemon=True).start()

    def _run_full(self):   self._start_thread('full')
    def _run_resume(self): self._start_thread('resume')
    def _run_retry(self):  self._start_thread('retry')

    def _cancel(self):
        if self.is_running:
            self._update_status("Megszakítás folyamatban… kérem várjon.")
            self.stop_event.set()
            self.btn_cancel.config(state=tk.DISABLED)

def start_gui():
    root = tk.Tk()
    PlantMirrorApp(root)
    root.mainloop()
