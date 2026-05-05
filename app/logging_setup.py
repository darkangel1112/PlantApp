import logging
import os

def setup_logging(target_dir: str):
    log_dir = os.path.join(target_dir, "logs")
    os.makedirs(log_dir, exist_ok=True)
    
    app_log = os.path.join(log_dir, "app.log")
    err_log = os.path.join(log_dir, "errors.log")

    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    
    # Csak akkor adjuk hozzá a fájl handlereket, ha még nincsenek
    has_file_handler = any(isinstance(h, logging.FileHandler) for h in root_logger.handlers)
    
    if not has_file_handler:
        # App log
        fh = logging.FileHandler(app_log, encoding='utf-8')
        fh.setLevel(logging.INFO)
        fh.setFormatter(formatter)
        
        # Error log
        eh = logging.FileHandler(err_log, encoding='utf-8')
        eh.setLevel(logging.ERROR)
        eh.setFormatter(formatter)
        
        root_logger.addHandler(fh)
        root_logger.addHandler(eh)

    has_stream_handler = any(isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler) for h in root_logger.handlers)
    if not has_stream_handler:
        ch = logging.StreamHandler()
        ch.setLevel(logging.INFO)
        ch.setFormatter(formatter)
        root_logger.addHandler(ch)
