"""Uruchamia wszystkie moduly testowe (test_*.py) z tego katalogu. Kod wyjscia 1 przy bledzie.
Uruchom: python3 tests/run_tests.py
"""
import glob
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

if __name__ == '__main__':
    zle = []
    for plik in sorted(glob.glob(os.path.join(HERE, 'test_*.py'))):
        nazwa = os.path.basename(plik)
        print(f"=== {nazwa} ===")
        r = subprocess.run([sys.executable, plik], cwd=HERE)
        if r.returncode:
            zle.append(nazwa)
    print()
    if zle:
        print('BLEDY w:', ', '.join(zle))
    else:
        print('wszystkie moduly testowe OK')
    sys.exit(1 if zle else 0)
