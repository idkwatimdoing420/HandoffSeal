"""Offline, detached owner approval for an exact HandoffSeal release review.

This is not Authenticode and cannot publish anything. The owner-controlled
environment must protect its trusted public key setting and signing key.
"""
import base64
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

OWNER_KEY_ENV = 'HANDOFFSEAL_OWNER_APPROVAL_KEY'
NAMESPACE = 'handoffseal-publication-v1'
PRINCIPAL = 'handoffseal-release-owner'
MAX_RECEIPT = 8192
MAX_SIGNATURE = 16384
LIFETIME = timedelta(hours=24)
TARGET = re.compile(r'github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@v[0-9]+\.[0-9]+\.[0-9]+(?:[-.][A-Za-z0-9.-]+)?\Z')


def private_path(repo, path, *, exists=True):
    path = Path(path)
    if path.is_symlink() or path.resolve().is_relative_to(repo.resolve()):
        raise ValueError('Review material must remain outside the source checkout')
    if exists and not path.is_file():
        raise ValueError('Review material unavailable')
    return path.resolve()


def bounded_read(repo, path, limit):
    path = private_path(repo, path)
    with path.open('rb') as handle:
        data = handle.read(limit+1)
    if not data or len(data)>limit:
        raise ValueError('Invalid review material')
    return data


def exact_fields(commit, review_scope, target):
    if not TARGET.fullmatch(target or ''):
        raise ValueError('An exact public repository and version are required')
    return {'schema':1,'decision':'allow-publication','scope':'public-release',
            'commit':commit,'review_scope':review_scope,'target':target}


def prepare(repo, path, commit, review_scope, target, *, now=None):
    now = now or datetime.now(timezone.utc)
    path = private_path(repo, path, exists=False)
    receipt = exact_fields(commit, review_scope, target)
    receipt['expires_at'] = (now+LIFETIME).isoformat(timespec='seconds')
    # Never overwrite any existing approval; creating this template performs no approval.
    flags = os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0)
    with os.fdopen(os.open(path,flags,0o600),'wb') as handle:
        handle.write((json.dumps(receipt,sort_keys=True,indent=2)+'\n').encode('utf-8'))


def verify(repo, receipt_path, signature_path, commit, review_scope, target, *, now=None):
    now = now or datetime.now(timezone.utc)
    receipt_bytes = bounded_read(repo, receipt_path, MAX_RECEIPT)
    receipt = json.loads(receipt_bytes)
    expected = exact_fields(commit, review_scope, target)
    if not isinstance(receipt,dict) or set(receipt)!=(set(expected)|{'expires_at'}):
        raise ValueError('Invalid owner receipt')
    if any(receipt[k]!=v for k,v in expected.items()):
        raise ValueError('Owner receipt does not bind the exact release')
    deadline = datetime.fromisoformat(receipt['expires_at'])
    if deadline.tzinfo is None or not now<deadline<=now+LIFETIME:
        raise ValueError('Expired or invalid owner review lifetime')
    keypath = os.environ.get(OWNER_KEY_ENV)
    if not keypath:
        raise ValueError('No owner-controlled approval trust anchor configured')
    keydata = bounded_read(repo, keypath, 4096)
    # A single raw Ed25519 public key, never an arbitrary allowed-signers
    # file whose principal or options could grant unexpected authority.
    key = keydata.decode('ascii').strip().split()
    if len(key)<2 or key[0]!='ssh-ed25519' or len(keydata.strip().splitlines())!=1:
        raise ValueError('Invalid owner approval public key')
    blob = base64.b64decode(key[1],validate=True)
    prefix = b'\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20'
    if len(blob)!=len(prefix)+32 or not blob.startswith(prefix):
        raise ValueError('Invalid owner approval public key')
    signature = bounded_read(repo, signature_path, MAX_SIGNATURE)
    # Snapshot both public inputs; the verified bytes are exactly those parsed.
    # Output from the verifier is deliberately not copied to public logs.
    with tempfile.TemporaryDirectory(prefix='seal-owner-review-') as temp:
        root = Path(temp)
        allowed = root/'allowed_signers'
        signed = root/'receipt.sig'
        allowed.write_text(f'{PRINCIPAL} ssh-ed25519 {key[1]}\n',encoding='ascii')
        signed.write_bytes(signature)
        result = subprocess.run(['ssh-keygen','-Y','verify','-f',str(allowed),
                                 '-I',PRINCIPAL,'-n',NAMESPACE,'-s',str(signed)],
                                input=receipt_bytes,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                timeout=15,check=False)
        if result.returncode:
            raise ValueError('Detached owner approval signature invalid')
