"""The few Buffer calls we need (https://developers.buffer.com). Every post is created as a draft; nothing here can publish."""
import base64, json, os, re, urllib.error, urllib.request

API, UPLOADS = 'https://api.buffer.com', 'https://uploads.buffer.com/uploads'
ACCOUNT = 'parkcitypow'   # only channels with this name are used, so a personal account connected to the same Buffer never gets a draft
SERVICES = dict(instagram='instagram', facebook='facebook', twitter='x')   # Buffer's name: ours

ORGS = 'query { account { organizations { id } } }'
CHANNELS = 'query($org: OrganizationId!) { channels(input: {organizationId: $org}) { id name displayName service type isLocked isDisconnected } }'
POST = 'query($id: PostId!) { post(input: {id: $id}) { id status text } }'
CREATE = '''mutation($input: CreatePostInput!) { createPost(input: $input) {
  ... on PostActionSuccess { post { id status text } } ... on MutationError { message } } }'''
DELETE = 'mutation($id: PostId!) { deletePost(input: {id: $id}) { ... on DeletePostSuccess { id } ... on MutationError { message } } }'


class BufferError(RuntimeError):
    def __init__(self, message, code=None): super().__init__(message); self.code = code


def send(url, data, headers):
    req = urllib.request.Request(url, data=data, method='POST', headers={
        'Authorization': 'Bearer ' + os.environ['BUFFER_API_KEY'].strip(), 'User-Agent': 'social-drafts/1.0', **headers})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        raise BufferError(f'Buffer answered {e.code}: {e.read(400).decode("utf-8", "replace")}', e.code) from None
    except (urllib.error.URLError, TimeoutError, ValueError) as e: raise BufferError(f'Buffer could not be reached: {e}') from None


def call(query, **variables):
    r = send(API, json.dumps(dict(query=query, variables=variables)).encode(), {'Content-Type': 'application/json'})
    if r.get('errors'):
        e = r['errors'][0]; raise BufferError(e.get('message', 'unknown error'), (e.get('extensions') or {}).get('code'))
    return r['data']


def channels():
    """Our channels as {'instagram': {...}, ...}, plus a list of problems to show."""
    plain = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower())
    found, notes = {}, []
    for org in call(ORGS)['account']['organizations']:
        for c in call(CHANNELS, org=org['id'])['channels']:
            name = SERVICES.get(c['service'])
            if not name or ACCOUNT not in (plain(c['name']), plain(c['displayName'])): continue
            if c['isLocked'] or c['isDisconnected']: notes.append(f'{name} is {"locked" if c["isLocked"] else "disconnected"} in Buffer'); continue
            found[name] = dict(c, org=org['id'])
            if name == 'instagram' and c['type'] == 'profile': notes.append('instagram is a personal account, so Buffer can only send a reminder to post by hand')
    return found, notes + [f'{n} is not connected in Buffer' for n in SERVICES.values() if n not in found and not any(x.startswith(n) for x in notes)]


def upload(path, org):
    b64 = lambda s: base64.b64encode(s.encode()).decode()
    with open(path, 'rb') as f: data = f.read()
    r = send(UPLOADS, data, {'Tus-Resumable': '1.0.0', 'Content-Type': 'application/offset+octet-stream', 'Upload-Length': str(len(data)),
                             'Upload-Metadata': f'filename {b64(os.path.basename(path))},organizationId {b64(org)}'})
    if r.get('status') != 'ready': raise BufferError(f'the picture is not ready: {r.get("status")}')
    return r['id']


def draft_input(name, channel, text, image, alt):
    meta = dict(instagram=dict(instagram=dict(type='post', shouldShareToFeed=True)), facebook=dict(facebook=dict(type='post')))
    i = dict(channelId=channel['id'], text=text, saveToDraft=True, mode='addToQueue', needsApproval=False,
             schedulingType='notification' if name == 'instagram' and channel['type'] == 'profile' else 'automatic',
             assets=[dict(image=dict(id=image, metadata=dict(altText=alt)))])
    return i | (dict(metadata=meta[name]) if name in meta else {})


def create_draft(name, channel, text, image, alt):
    r = call(CREATE, input=draft_input(name, channel, text, image, alt))['createPost']
    if not r.get('post'): raise BufferError(f'{name}: {r.get("message", "no reason given")}')
    if r['post']['status'] != 'draft': delete(r['post']['id']); raise BufferError(f'{name}: Buffer did not keep it as a draft, so it was deleted')
    return r['post']


def get(post_id):
    """The post as it is now, or None if it was deleted."""
    try: return call(POST, id=post_id)['post']
    except BufferError as e:
        if e.code == 'NOT_FOUND': return None
        raise


def delete(post_id):
    r = call(DELETE, id=post_id)['deletePost']
    if not r.get('id'): raise BufferError(f'could not delete a draft: {r.get("message")}')
