"""Record a clean portable validation log, preserving the real exit status."""
import subprocess
import sys
from pathlib import Path

root=Path(__file__).resolve().parents[1]
result=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v'],
                      cwd=root,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(root/'artifacts'/'test_results.txt').write_text(result.stdout,encoding='utf-8')
print(result.stdout)
raise SystemExit(result.returncode)
