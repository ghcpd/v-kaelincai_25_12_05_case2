import importlib.util
import inspect
import sys
import traceback
from pathlib import Path

TEST_MODULE = 'tests.test_post_change'
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))


def run_module_tests(module_name: str):
    module_path = ROOT / module_name.replace('.', '/')
    module_file = Path(str(module_path) + '.py')
    spec = importlib.util.spec_from_file_location(module_name, module_file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    failures = 0
    total = 0
    for name, obj in inspect.getmembers(mod, inspect.isfunction):
        if name.startswith('test_'):
            total += 1
            try:
                print(f'RUN {name}...')
                obj()
                print(f'PASS {name}')
            except AssertionError as e:
                failures += 1
                print(f'FAIL {name}: AssertionError: {e}')
            except Exception as e:
                failures += 1
                print(f'ERROR {name}: {type(e).__name__}: {e}')
                traceback.print_exc()

    print(f'Ran {total} tests: {total-failures} passed, {failures} failed')
    return failures


if __name__ == '__main__':
    failures = run_module_tests(TEST_MODULE)
    if failures:
        sys.exit(1)
