import json
import subprocess
import sys
from pathlib import Path
from run_tests import run_module_tests
from src.appointment_service import store

ROOT = Path(__file__).parent

if __name__ == '__main__':
    # Run tests via our runner
    failures = run_module_tests('tests.test_post_change')
    results = {
        'failures': failures,
        'total_tests': 7,
        'metrics': store.metrics,
        'outbox_count': len(store.outbox),
        'appointments': len(store.appts)
    }
    p = ROOT / 'results' / 'results_post.json'
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2)
    print('Wrote', p)
    sys.exit(0 if failures == 0 else 1)