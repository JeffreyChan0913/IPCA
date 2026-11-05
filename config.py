from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT.parent / 'data'
PROCESSED = ROOT / 'data'
RESULTS = ROOT / 'results'
MEMORY = '60GB'
THREADS = 6
START = '2002-07-01'
END = '2020-12-31'
FACTORS = 5
MINIMUM_TRAIN_MONTHS = 60
