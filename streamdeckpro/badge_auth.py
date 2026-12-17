"""Linux Secret Service credentials scoped to the badge provider and server."""
import json
import os
import re
import sys
from urllib.parse import urlsplit


class BadgeError(Exception):
    """Short, non-sensitive error suitable for a key display."""


def wallet():
    import gi
    gi.require_version('Secret', '1')
    from gi.repository import Secret
    schema = Secret.Schema.new('org.streamdeckpro.Badge', Secret.SchemaFlags.NONE, {
        'service': Secret.SchemaAttributeType.STRING,
        'origin': Secret.SchemaAttributeType.STRING,
    })
    return Secret, schema


def credentials(action, service, origin, token=''):
    try:
        secret, schema = wallet()
        attrs = {'service': service, 'origin': origin.rstrip('/')}
        if action == 'save':
            if not secret.password_store_sync(schema, attrs, None, 'StreamDeckPro ' + service, token, None):
                raise BadgeError('Keyring')
        elif action == 'remove':
            secret.password_clear_sync(schema, attrs, None)
        else:
            return secret.password_lookup_sync(schema, attrs, None)
    except Exception:
        raise BadgeError('Keyring') from None


def token_for(service, origin):
    if not origin:
        raise BadgeError('URL')
    env = os.getenv('SDP_HA_TOKEN' if service == 'ha' else 'SDP_TODIZZLE_TOKEN')
    if env:
        return env
    token = credentials('lookup', service, origin)
    if not token:
        raise BadgeError('Token')
    return token


def manage(action, service, origin, token='', target=''):
    from .effects import fetch
    try:
        base = urlsplit(origin)
        if (service not in ('ha', 'todizzle') or not base.hostname or base.username is not None
                or base.path not in ('', '/') or base.query or base.fragment
                or not (base.scheme == 'https' or (service == 'ha' and base.scheme == 'http'))):
            raise BadgeError('URL')
        if action == 'status':
            return {'success': True, 'saved': bool(credentials('lookup', service, origin))}
        if token and (not token.isascii() or not token.isprintable() or ' ' in token):
            raise BadgeError('Auth')
        if action == 'test':
            if service == 'ha':
                if not re.fullmatch(r'[a-z0-9_]+\.[a-z0-9_]+', target):
                    raise BadgeError('Missing')
                path = '/api/states/' + target
            else:
                path = '/api/checklists'
            supplied = token or credentials('lookup', service, origin)
            if not supplied:
                raise BadgeError('Token')
            data = fetch(base, path, supplied, home_assistant=service == 'ha')
            if service == 'todizzle':
                rows = data['data'] if isinstance(data, dict) else data
                if not any(str(row['id']) == target and 'unchecked_items_count' in row for row in rows):
                    raise BadgeError('Missing')
            elif not isinstance(data, dict) or 'state' not in data:
                raise BadgeError('Missing')
        elif action == 'remove' or (action == 'save' and token):
            credentials(action, service, origin, token)
        else:
            raise BadgeError('Token')
        return {'success': True}
    except BadgeError as error:
        return {'success': False, 'message': str(error)}
    except Exception:
        return {'success': False, 'message': 'Offline'}


def main():
    # Secrets travel over stdin, never argv. Only status goes back to Electron.
    print(json.dumps(manage(**json.load(sys.stdin))))
