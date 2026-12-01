"""Regenera manifesto e imagens estáticas a partir das mesmas ações do plugin."""
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from panel import ACTIONS, action_name, tile

manifest = {
    'apiVersion': 1, 'id': 'star-cockpit', 'name': 'Star Citizen', 'version': '0.1.2',
    'description': 'Controle nave, energia e equipamento pessoal com imagens que acompanham o estado do jogo.',
    'image': 'icons/star-cockpit.png',
    'platforms': {'linux-amd64': 'bin/star-cockpit', 'windows-amd64': 'bin/star-cockpit.exe'},
    'actions': [],
}
(ROOT / 'icons/actions').mkdir(parents=True, exist_ok=True)
for identifier, key in ACTIONS.items():
    icon = f'icons/actions/{identifier}.png'
    status, tone = ('SEM DADO', 'neutral') if key.field else (key.hint, 'cmd')
    tile(key, status, tone).save(ROOT / icon)
    manifest['actions'].append({'id':identifier, 'name':action_name(key), 'icon':icon})
(ROOT / 'go-deck-plugin.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
