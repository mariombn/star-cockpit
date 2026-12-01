"""Exercita o protocolo do binário publicado sem enviar atalhos ao computador."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
platform = 'windows-amd64' if os.name == 'nt' else 'linux-amd64'
messages = [
    {'type': 'start', 'apiVersion': 1},
    {'type': 'press', 'id': 'probe', 'action': 'status-health', 'buttonId': 'test', 'settings': {}},
]
# Aguarda o estado e o resultado antes de fechar o stdin, como faz o host real.
# O subprocesso externo dá limite também à leitura bloqueante de pipes no Windows.
if '--child' not in sys.argv:
    with tempfile.TemporaryDirectory() as temp:
        with ZipFile(root / f'go-deck-plugin-{platform}.zip') as package:
            package.extractall(temp)
        subprocess.run([sys.executable, __file__, '--child', temp], check=True, timeout=45)
else:
    directory = Path(sys.argv[2])
    manifest = json.loads((directory / 'go-deck-plugin.json').read_text('utf-8'))
    expected = {a['id'] for a in manifest['actions']}
    seen = set()
    exe = directory / manifest['platforms'][platform]
    exe.chmod(0o755)
    with subprocess.Popen([str(exe)], cwd=directory, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, encoding='utf-8') as process:
        for message in messages:
            process.stdin.write(json.dumps(message) + '\n')
        process.stdin.flush()
        result_ok = False
        for line in process.stdout:
            msg = json.loads(line)
            if msg.get('type') == 'result' and msg.get('id') == 'probe':
                assert msg['ok'], msg
                result_ok = True
            if msg.get('type') == 'state':
                image = base64.b64decode(msg['icon'].split(',', 1)[1], validate=True)
                assert image.startswith(b'\x89PNG\r\n\x1a\n'), msg['action']
                seen.add(msg['action'])
            if result_ok and seen == expected:
                break
        process.stdin.close()
        # Continua drenando o stdout até o fim do refresh em andamento.
        for _ in process.stdout:
            pass
        assert process.wait(timeout=10) == 0 and result_ok and seen == expected
