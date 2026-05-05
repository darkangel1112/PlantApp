import os

NEBIH_SEARCH_URL = "https://novenyvedoszer.nebih.gov.hu/Engedelykereso/kereso"
DEFAULT_TARGET_DIR = os.environ.get("NEBIH_TARGET_DIR", os.path.join(os.path.expanduser("~"), "NÉBIH_Offline_Tükör"))

# Timeout-ok (ms) Playwright-hoz
PAGE_LOAD_TIMEOUT = 120000
POPUP_WAIT_TIMEOUT = 120000

# Szünet a kérések között (másodperc)
DELAY_BETWEEN_PAGES = 1.0
DELAY_BETWEEN_POPUPS = 1.5
DELAY_BETWEEN_PDFS = 1.0

# Chunk méret fájl letöltéshez
DOWNLOAD_CHUNK_SIZE = 1024 * 256
