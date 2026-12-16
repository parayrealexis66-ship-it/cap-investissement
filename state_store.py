"""Persist public news delivery state on a dedicated GitHub branch; no webhook stored."""
import base64
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

BRANCH = 'bot-state'
PATH = '.state/seen.json'


def request(path, method='GET', payload=None):
    url = 'https://api.github.com/repos/' + os.environ['GITHUB_REPOSITORY'] + path
    req = urllib.request.Request(url, method=method, data=json.dumps(payload).encode() if payload is not None else None,
        headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'], 'Accept':'application/vnd.github+json', 'X-GitHub-Api-Version':'2022-11-28', 'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise RuntimeError(f'GitHub state storage HTTP {exc.code}') from None


def state_document(content):
    data = json.loads(content)
    if not isinstance(data, dict) or data.get('version') != 2 or not isinstance(data.get('feeds'), dict):
        raise ValueError('Invalid delivery history')


def read_remote_state(remote):
    sha = remote.get('sha', '')
    if not isinstance(sha, str) or len(sha) != 40 or any(c not in '0123456789abcdef' for c in sha):
        raise ValueError('Invalid state blob SHA')
    source = remote
    if remote.get('encoding') == 'none' and not remote.get('content'):
        # Contents omits inline data above 1 MiB. Read the exact version we inspected.
        source = request('/git/blobs/'+sha)
        if not source or source.get('sha') != sha:
            raise ValueError('Missing or mismatched state blob')
    if source.get('encoding') != 'base64':
        raise ValueError('Unsupported delivery history encoding')
    content = base64.b64decode(''.join(source['content'].split()), validate=True)
    header = f'blob {len(content)}'.encode() + bytes(1)
    if hashlib.sha1(header + content).hexdigest() != sha:
        raise ValueError('Delivery history checksum mismatch')
    state_document(content)
    return content


def main(mode):
    if mode not in ('restore', 'save'):
        raise ValueError('Invalid delivery history operation')
    remote = request('/contents/'+PATH+'?ref='+BRANCH)
    local = Path(PATH)
    if mode == 'restore':
        if remote is not None:
            content = read_remote_state(remote)
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_bytes(content)
            print('État durable restauré depuis bot-state.')
        else:
            print('Premier démarrage du stockage durable ; reprise du cache existant si disponible.')
        return
    if not local.exists():
        return
    content = local.read_bytes()
    state_document(content)
    if remote is not None and read_remote_state(remote) == content:
        print('État déjà sauvegardé.'); return
    if request('/git/ref/heads/'+BRANCH) is None:
        base = request('/git/ref/heads/main')
        request('/git/refs', 'POST', {'ref':'refs/heads/'+BRANCH,'sha':base['object']['sha']})
    payload = {'message':'Update public RSS delivery history','branch':BRANCH,'content':base64.b64encode(content).decode()}
    if remote is not None: payload['sha']=remote['sha']
    if request('/contents/'+PATH, 'PUT', payload) is None:
        raise RuntimeError('Delivery history save not acknowledged')
    print('État durable sauvegardé dans bot-state.')


if __name__ == '__main__':
    try:
        main(sys.argv[1])
    except Exception:
        print('::error::Impossible de synchroniser le suivi durable GitHub. Publication interrompue ou sauvegarde à reprendre.', file=sys.stderr)
        sys.exit(1)
