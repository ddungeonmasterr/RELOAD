"""Run from the project folder: python tools/check_ai.py. Does not call external APIs."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reload_app.services.ai import self_check

result = self_check()
assert len(result['datasets']) == 3
assert result['datasets'][0]['results'][0]['risk'] < .35
assert result['datasets'][1]['results'][0]['risk'] > .65
assert result['metrics']['brier'] < result['metrics']['baseline_brier']
print(json.dumps(result, ensure_ascii=False, indent=2))
