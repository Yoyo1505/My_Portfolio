from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RESULTS_DIR = ROOT / "results"
PRICES_PATH = DATA_DIR / "prices.csv"
SOURCE_PATH = DATA_DIR / "source.txt"

TICKERS = ["SPY", "QQQ", "IWM", "TLT", "GLD", "XLF", "XLE", "XLK"]
MARKET = "SPY"
YEARS = 8
SEED = 42

SOURCE_REAL = "real"
SOURCE_SYNTH = "sintetico"
LABEL_REAL = "yfinance (datos reales de cierre y volumen)"
LABEL_SYNTH = "SINTETICO (datos simulados, NO son precios reales)"

HORIZON = 5
INIT_TRAIN = 504
RETRAIN_EVERY = 63
RIDGE_ALPHA = 10.0
COV_WINDOW = 60
GAMMA = 10.0
MAX_WEIGHT = 0.30
COST_BPS = 10.0
TURNOVER_PENALTY = 0.0002
EXEC_LAG = 2
TRADING_DAYS = 252

DD_STOP = -0.20
MAX_TURNOVER = 0.50
STALE_DAYS = 5
BOOT_BLOCK = 21
BOOT_N = 2000
