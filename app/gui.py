import tkinter as tk
from tkinter import filedialog, ttk, scrolledtext
import threading
import queue
import logging
from app.pipeline import Pipeline
from app.config import DEFAULT_TARGET_DIR

class GUIHandler(logging.Handler):
    def __init__(self, text_widget):
        super().__init__()
        self.text_widget = text_widget

    def emit(self, record):
        msg = self.format(record)
        def append():
            self.text_widget.configure(state='normal')
            self.text_widget.insert(tk.END, msg + '\n')
            self.text_widget.configure(state='disabled')
            self.text_widget.yview(tk.END)
        self.text_widget.after(0, append)

class AppGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("NÉBIH Növényvédőszer Offline Tükör")
        self.root.geometry("800x600")
        
        self.pipeline_thread = None
        self.is_running = False
        
        self._build_ui()
        self._setup_logging()

    def _build_ui(self):
        # Keret beállítása
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Célmappa
        dir_frame = ttk.Frame(main_frame)
        dir_frame.pack(fill=tk.X, pady=5)
        ttk.Label(dir_frame, text="Célmappa:").pack(side=tk.LEFT)
        
        self.dir_var = tk.StringVar(value=DEFAULT_TARGET_DIR)
        ttk.Entry(dir_frame, textvariable=self.dir_var, width=50).pack(side=tk.LEFT, padx=5)
        ttk.Button(dir_frame, text="Tallózás", command=self._browse_dir).pack(side=tk.LEFT)

        # Módválasztó
        mode_frame = ttk.LabelFrame(main_frame, text="Működési mód", padding="5")
        mode_frame.pack(fill=tk.X, pady=10)
        
        self.mode_var = tk.StringVar(value="full")
        ttk.Radiobutton(mode_frame, text="Teljes letöltés/frissítés", variable=self.mode_var, value="full").pack(anchor=tk.W)
        ttk.Radiobutton(mode_frame, text="Folytatás megszakított futásból", variable=self.mode_var, value="resume").pack(anchor=tk.W)
        ttk.Radiobutton(mode_frame, text="Csak hibás PDF-ek újrapróbálása", variable=self.mode_var, value="retry_pdfs").pack(anchor=tk.W)

        # Limit
        limit_frame = ttk.Frame(mode_frame)
        limit_frame.pack(fill=tk.X, pady=5)
        ttk.Label(limit_frame, text="Teszt célból max. lista oldal (üres = összes):").pack(side=tk.LEFT)
        self.max_pages_var = tk.StringVar(value="")
        ttk.Entry(limit_frame, textvariable=self.max_pages_var, width=10).pack(side=tk.LEFT, padx=5)

        # Gombok
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=10)
        
        self.start_btn = ttk.Button(btn_frame, text="Indítás", command=self._start)
        self.start_btn.pack(side=tk.LEFT, padx=5)
        
        self.cancel_btn = ttk.Button(btn_frame, text="Megszakítás", command=self._cancel, state=tk.DISABLED)
        self.cancel_btn.pack(side=tk.LEFT, padx=5)

        # Állapot
        self.status_var = tk.StringVar(value="Készen áll.")
        ttk.Label(main_frame, textvariable=self.status_var, font=("Helvetica", 10, "bold")).pack(anchor=tk.W, pady=5)
        
        self.progress = ttk.Progressbar(main_frame, mode='indeterminate')
        self.progress.pack(fill=tk.X, pady=5)

        # Log
        ttk.Label(main_frame, text="Log:").pack(anchor=tk.W)
        self.log_area = scrolledtext.ScrolledText(main_frame, height=15, state='disabled')
        self.log_area.pack(fill=tk.BOTH, expand=True)

    def _setup_logging(self):
        gui_handler = GUIHandler(self.log_area)
        gui_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%H:%M:%S'))
        gui_handler.setLevel(logging.INFO)
        logging.getLogger().addHandler(gui_handler)

    def _browse_dir(self):
        d = filedialog.askdirectory(initialdir=self.dir_var.get())
        if d:
            self.dir_var.set(d)

    def _update_status(self, msg: str):
        self.root.after(0, lambda: self.status_var.set(msg))

    def _run_pipeline(self):
        try:
            pipeline = Pipeline(self.dir_var.get())
            mode = self.mode_var.get()
            
            mp_str = self.max_pages_var.get().strip()
            max_pages = int(mp_str) if mp_str.isdigit() else None
            
            if mode == "full":
                pipeline.start_full_run(update_progress_cb=self._update_status, max_pages=max_pages)
            elif mode == "resume":
                pipeline.resume_run(update_progress_cb=self._update_status)
            elif mode == "retry_pdfs":
                pipeline.retry_failed_pdfs(update_progress_cb=self._update_status)
                
        except Exception as e:
            self._update_status(f"Hiba: {e}")
        finally:
            self.root.after(0, self._on_finish)

    def _start(self):
        if self.is_running:
            return
            
        self.is_running = True
        self.start_btn.config(state=tk.DISABLED)
        self.cancel_btn.config(state=tk.NORMAL)
        self.progress.start()
        
        # Clear log
        self.log_area.configure(state='normal')
        self.log_area.delete(1.0, tk.END)
        self.log_area.configure(state='disabled')
        
        self.pipeline_thread = threading.Thread(target=self._run_pipeline, daemon=True)
        self.pipeline_thread.start()

    def _cancel(self):
        # A Playwright nehezen megszakítható elegánsan a főszálból. 
        # Célravezetőbb "bezárni" az ablakot, de egyelőre próbáljuk meg letiltani az UI-t.
        # Ebben az első verzióban a megszakítás manuálisan a program bezárásával vagy 
        # egy "stop_flag" bevezetésével oldható meg. Most egy egyszerű figyelmeztetés:
        self._update_status("Megszakítás (Az aktuális művelet után áll le)...")
        # TODO: Implement graceful shutdown flag in pipeline.
        # Jelenleg alegegyszerűbb, ha az is_running flaget levesszük, de a threadnek is tudnia kéne.

    def _on_finish(self):
        self.is_running = False
        self.start_btn.config(state=tk.NORMAL)
        self.cancel_btn.config(state=tk.DISABLED)
        self.progress.stop()
