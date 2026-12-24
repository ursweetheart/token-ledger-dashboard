"""Single admin account: password login that yields a short-lived session token.

The account lives in a small JSON file, not in `.env`: the connection worker
fingerprints `.env`, so a password change there would show up as drift. The file is
read on every check, so changing the password (or deleting the file) takes effect at
once and ends the sessions opened with the old one.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
import unicodedata

SESSION_SECONDS = 8 * 3600
MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60
MIN_PASSWORD = 8
MAX_PASSWORD = 256
USERNAME = re.compile(r'[A-Za-z0-9._-]{3,32}')
SCRYPT = {'n': 2 ** 14, 'r': 8, 'p': 1, 'dklen': 32}


class Locked(Exception):
    def __init__(self, retry_after):
        super().__init__('Too many failed logins')
        self.retry_after = retry_after


def _derive(password, salt):
    # NFC: Vietnamese input methods emit the same letter as one or as two code points.
    return hashlib.scrypt(unicodedata.normalize('NFC', password).encode(), salt=salt, **SCRYPT)


def make_account(username, password):
    if not USERNAME.fullmatch(username):
        raise ValueError('Username: 3-32 characters, letters, digits, dot, dash or underscore')
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise ValueError(f'Password: {MIN_PASSWORD}-{MAX_PASSWORD} characters')
    salt = secrets.token_bytes(16)
    return {'username': username, 'salt': salt.hex(), 'hash': _derive(password, salt).hex()}


class AdminAuth:
    def __init__(self, path, clock=time.time):
        self.path, self.clock = path, clock
        self.sessions = {}      # sha256(token) -> (expires_at, account)
        self.failures, self.locked_until = 0, 0
        self.login_lock, self.session_lock = threading.Lock(), threading.Lock()

    def account(self):
        """The configured account, or None. An unreadable file means no admin login."""
        try:
            with open(self.path, encoding='utf-8-sig') as file:
                data = json.load(file)
            salt, digest = bytes.fromhex(data['salt']), bytes.fromhex(data['hash'])
            if USERNAME.fullmatch(data['username']) and len(salt) >= 16 and len(digest) == SCRYPT['dklen']:
                return data['username'], salt, digest
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return None

    def login(self, username, password):
        """(token, username, expires_at), or None when refused. Raises Locked."""
        # One attempt at a time, so parallel guesses cannot slip past the counter.
        with self.login_lock:
            now = self.clock()
            if now < self.locked_until:
                raise Locked(int(self.locked_until - now) + 1)
            account = self.account()
            if account is None:
                return None
            name, salt, digest = account
            # Always hash, so response time does not reveal whether the username is right.
            password_ok = secrets.compare_digest(_derive(password, salt), digest)
            name_ok = secrets.compare_digest(username.strip().lower().encode(), name.lower().encode())
            if not (password_ok and name_ok):
                self.failures += 1
                if self.failures >= MAX_FAILURES:
                    self.failures, self.locked_until = 0, now + LOCK_SECONDS
                    raise Locked(LOCK_SECONDS)
                return None
            self.failures = 0
        token, expires = secrets.token_urlsafe(32), now + SESSION_SECONDS
        with self.session_lock:
            self.sessions = {k: v for k, v in self.sessions.items() if v[0] > now}
            self.sessions[self._key(token)] = (expires, account)
        return token, name, expires

    @staticmethod
    def _key(token):
        return hashlib.sha256(token.encode()).digest()

    def user(self, token):
        """Username of a live session, else None."""
        with self.session_lock:
            session = self.sessions.get(self._key(token))
        if session is None or session[0] <= self.clock() or session[1] != self.account():
            return None
        return session[1][0]

    def logout(self, token):
        with self.session_lock:
            self.sessions.pop(self._key(token), None)


def build_router(auth):
    # Imported here so the password command below needs only the standard library.
    from fastapi import APIRouter, Depends, HTTPException
    from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
    router = APIRouter(prefix='/api/auth', tags=['Admin login'])
    bearer = HTTPBearer(auto_error=False)

    @router.post('/login')
    def login(body: dict):
        username, password = body.get('username'), body.get('password')
        if not isinstance(username, str) or not isinstance(password, str) \
                or len(username) > 64 or len(password) > MAX_PASSWORD:
            raise HTTPException(422, 'Provide username and password')
        if auth.account() is None:
            raise HTTPException(503, 'Admin account is not configured')
        try:
            result = auth.login(username, password)
        except Locked as exc:
            raise HTTPException(429, 'Too many failed logins',
                                headers={'Retry-After': str(exc.retry_after)}) from None
        if result is None:
            raise HTTPException(401, 'Wrong username or password')
        return dict(zip(('token', 'username', 'expires_at'), result))

    @router.post('/logout', status_code=204)
    def logout(cred: HTTPAuthorizationCredentials | None = Depends(bearer)):
        if cred is not None:
            auth.logout(cred.credentials)

    return router


if __name__ == '__main__':
    # Called by set-admin-password.ps1: base64 on stdin keeps the password out of the
    # process list and out of the console code page.
    try:
        secret = base64.b64decode(sys.stdin.read().strip(), validate=True).decode()
        print(json.dumps(make_account(os.environ.get('NEW_ADMIN_USERNAME', ''), secret)))
    except ValueError as error:
        sys.exit(str(error))
