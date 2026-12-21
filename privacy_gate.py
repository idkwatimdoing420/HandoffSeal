"""Offline Privacy and Intellectual Property Protection Gate. No network or publishing capability."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import unicodedata
import zipfile

from handoffseal import git
import release_approval

MAX_FILE = 128 * 1024 * 1024
MAX_TOTAL = 512 * 1024 * 1024
MAX_ENTRIES = 20000
MAX_DEPTH = 3
POLICY_ENV = 'HANDOFFSEAL_PRIVATE_DENYLIST'
RULES = {
    'private-key': re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----'),
    'github-token': re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})'),
    'cloud-access-key': re.compile(rb'(?:AKIA|ASIA)[A-Z0-9]{16}'),
    'provider-key': re.compile(rb'(?:sk-(?:proj-|ant-api\d+-|svcacct-)[A-Za-z0-9_-]{32,}|(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{36,})'),
}
PRIVATE_SUFFIXES = ('.sqlite','.sqlite3','.db','.pfx','.p12','.key','.pem','.kdbx')
ZIP_SUFFIXES = ('.zip','.whl','.jar')
OPAQUE_SUFFIXES = ('.7z','.rar','.tar','.tgz','.gz','.xz','.bz2','.zst','.lz4')
OPAQUE_MAGIC = (b'7z\xbc\xaf\x27\x1c',b'Rar!\x1a\x07',b'\x1f\x8b',b'\xfd7zXZ\x00',b'BZh',b'\x28\xb5\x2f\xfd',b'\x04\x22\x4d\x18')
PRIVATE_NAMES = {'handoff.json','credentials.json','secrets.json','privacy-approval.json',
                 'private-denylist.json','id_rsa','id_ed25519','.netrc'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def normalized(text):
    return unicodedata.normalize('NFKC',text).casefold()


def load_policy(raw):
    if raw is None:
        return ()
    value=json.loads(raw)
    if not isinstance(value,list) or not 1 <= len(value) <= 1000:
        raise ValueError('Invalid private policy')
    if any(not isinstance(v,str) or not 4<=len(v)<=300 or not v.strip() or not v.isprintable() for v in value):
        raise ValueError('Invalid private policy')
    return tuple(normalized(v) for v in value)


class Scanner:
    def __init__(self, policy=()):
        self.policy=policy
        self.findings=set()
        self.count=0
        self.bytes=0

    def flag(self, location, rule):
        # Matching values and paths can themselves be private. Only emit a stable fingerprint.
        self.findings.add((rule,sha(location.encode('utf-8','surrogateescape'))[:16]))

    def path(self, location):
        name=normalized(PurePosixPath(location.replace('\\','/')).name)
        if (name in PRIVATE_NAMES or name.endswith(PRIVATE_SUFFIXES)
                or name.endswith('.checkpoint.json') or name.startswith('private-handoff-')
                or name=='.env' or (name.startswith('.env.') and name!='.env.example')):
            self.flag(location,'private-file-type')
        if name.endswith(OPAQUE_SUFFIXES):
            self.flag(location,'uninspectable-archive')
        if any(v in normalized(location) for v in self.policy):
            self.flag(location,'owner-private-marker')

    def data(self, location, content, depth=0):
        self.path(location)
        self.count+=1
        self.bytes+=len(content)
        if len(content)>MAX_FILE or self.bytes>MAX_TOTAL or self.count>MAX_ENTRIES:
            raise ValueError('Scan budget exceeded; partition and review before release')
        # Inspect raw bytes and actual UTF-16 code units, not arbitrary NUL-deletion
        # (which may concatenate unrelated binary strings into apparent credentials).
        def views():
            yield content
            if b'\0' in content:
                for encoding in ('utf-16le','utf-16be'):
                    for offset in (0,1):
                        yield content[offset:].decode(encoding,errors='replace').encode('utf-8')
        for view in views():
            for rule,pattern in RULES.items():
                if pattern.search(view):
                    self.flag(location,rule)
            if self.policy:
                text=normalized(view.decode('utf-8',errors='replace'))
                if any(v in text for v in self.policy):
                    self.flag(location,'owner-private-marker')
        # ZIPs can contain data hidden from a raw byte scan. Do not extract to disk.
        if (location.lower().endswith(ZIP_SUFFIXES) or content.startswith(b'PK\x03\x04')
                or zipfile.is_zipfile(io.BytesIO(content))):
            if depth>=MAX_DEPTH:
                raise ValueError('Archive nesting exceeds scan budget')
            try:
                with zipfile.ZipFile(io.BytesIO(content)) as archive:
                    entries=archive.infolist()
                    if len(entries)>MAX_ENTRIES:
                        raise ValueError('Archive entry budget exceeded')
                    names=set()
                    for item in entries:
                        p=PurePosixPath(item.filename.replace('\\','/'))
                        name=normalized(p.as_posix())
                        kind=stat.S_IFMT(item.external_attr>>16)
                        if (p.is_absolute() or '..' in p.parts or ':' in name
                                or '\0' in item.orig_filename or name in names
                                or kind not in (0,stat.S_IFREG,stat.S_IFDIR)
                                or item.flag_bits & 1 or item.file_size>MAX_FILE):
                            raise ValueError('Unsafe, duplicate, encrypted or oversized archive entry')
                        names.add(name)
                        self.path(location+'!/'+item.filename)
                        if not item.is_dir():
                            self.data(location+'!/'+item.filename,archive.read(item),depth+1)
            except (zipfile.BadZipFile,RuntimeError,NotImplementedError) as exc:
                raise ValueError('Uninspectable ZIP artifact') from exc
        elif location.lower().endswith(OPAQUE_SUFFIXES) or content.startswith(OPAQUE_MAGIC) or content[257:262]==b'ustar':
            raise ValueError('Uninspectable archive; supply the complete unpacked payload')

    def report(self):
        return {'status':'BLOCKED' if self.findings else 'PASS',
                'files_or_members_checked':self.count,'bytes_scanned':self.bytes,
                'finding_count':len(self.findings),
                'findings':[{'rule':rule,'location_fingerprint':ref} for rule,ref in sorted(self.findings)]}


def scan_git(repo, scanner, history):
    head=git(repo,'rev-parse','--verify','HEAD').decode().strip()
    if history and git(repo,'rev-parse','--is-shallow-repository').decode().strip()!='false':
        raise ValueError('Full history is required')
    commits=git(repo,'rev-list','--all','HEAD').decode().splitlines() if history else [head]
    seen=set()
    zip_seen=set()
    for commit in commits:
        scanner.data('commit-message/'+commit,git(repo,'show','-s','--format=%B',commit))
        for record in git(repo,'ls-tree','-r','-z',commit).split(b'\0'):
            if not record:
                continue
            meta,path=record.split(b'\t',1)
            mode,kind,blob=meta.decode().split()
            location='git/'+path.decode('utf-8',errors='surrogateescape')
            scanner.path(location)
            if kind!='blob' or mode=='120000':
                scanner.flag(location,'unreviewed-link-or-submodule')
                continue
            zip_named=location.lower().endswith(ZIP_SUFFIXES)
            if blob not in seen or (zip_named and blob not in zip_seen):
                if int(git(repo,'cat-file','-s',blob))>MAX_FILE:
                    raise ValueError('Oversized Git object')
                scanner.data(location,git(repo,'cat-file','blob',blob))
                seen.add(blob)
                if zip_named:
                    zip_seen.add(blob)
    return head,sorted(commits),len(seen)


def unreviewed_link(path):
    info=path.lstat()
    return path.is_symlink() or bool(getattr(info,'st_file_attributes',0) & getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0))


def walk_error(exc):
    raise ValueError('Uninspectable payload directory') from exc


def scan_artifacts(scanner, artifacts, roots):
    inventory=[]
    for idx,file in enumerate(artifacts):
        if not file.is_file() or unreviewed_link(file) or file.stat().st_size>MAX_FILE:
            raise ValueError('Invalid release artifact')
        data=file.read_bytes()
        location=f'artifact/{idx}/{file.name}'
        scanner.data(location,data)
        inventory.append([location,sha(data)])
    for idx,root in enumerate(roots):
        if not root.is_dir() or unreviewed_link(root):
            raise ValueError('Invalid unpacked payload')
        count=0
        for directory,folders,files in os.walk(root,followlinks=False,onerror=walk_error):
            for name in sorted(folders+files):
                file=Path(directory)/name
                if unreviewed_link(file):
                    raise ValueError('Unreviewed link in release payload')
            for name in sorted(files):
                file=Path(directory)/name
                if not file.is_file() or file.stat().st_size>MAX_FILE:
                    raise ValueError('Invalid unpacked payload file')
                location=f'unpacked/{idx}/'+file.relative_to(root).as_posix()
                data=file.read_bytes()
                scanner.data(location,data)
                inventory.append([location,sha(data)])
                count+=1
        if not count:
            raise ValueError('Empty unpacked payload')
    return sorted(inventory)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',required=True,type=Path)
    p.add_argument('--history',action='store_true')
    p.add_argument('--artifact',action='append',default=[],type=Path)
    p.add_argument('--artifact-dir',action='append',default=[],type=Path)
    modes=p.add_mutually_exclusive_group()
    modes.add_argument('--public-source',action='store_true',help='Trusted pre-push source admission with private policy')
    modes.add_argument('--release',action='store_true')
    modes.add_argument('--prepare-approval',type=Path,help='Create unsigned private review request; never authorizes release')
    p.add_argument('--target',help='Exact release destination, e.g. github.com/example/project@v1.2.3')
    p.add_argument('--approval',type=Path,help='Private signed owner review receipt; not a source file')
    p.add_argument('--signature',type=Path,help='Detached owner review signature')
    args=p.parse_args(argv)
    try:
        args.repo=Path(git(args.repo,'rev-parse','--show-toplevel').decode().strip()).resolve()
        policy=load_policy(os.environ.get(POLICY_ENV))
        if args.public_source and (not policy or not args.history or git(args.repo,'status','--porcelain','--untracked-files=no')):
            raise ValueError('Public source requires private policy, full history and clean tracked checkout')
        review=args.release or args.prepare_approval is not None
        if review and (not policy or not args.history or not args.artifact or not args.artifact_dir or not args.target
                       or git(args.repo,'status','--porcelain','--untracked-files=no')):
            raise ValueError('Review requires private policy, full history, final artifact, unpacked payload, clean checkout and exact destination')
        if args.release and (not args.approval or not args.signature):
            raise ValueError('Release requires authenticated owner approval')
        if not args.release and (args.approval or args.signature):
            raise ValueError('Approval material is accepted only in release mode')
        if not review and args.target:
            raise ValueError('Destination belongs to the owner review')
        scanner=Scanner(policy)
        head,commits,blobs=scan_git(args.repo,scanner,args.history)
        inventory=scan_artifacts(scanner,args.artifact,args.artifact_dir)
        scope=sha(json.dumps([head,commits,sorted(policy),inventory],sort_keys=True,separators=(',',':')).encode())
        report=scanner.report()
        report.update(commit=head,commits_checked=len(commits),git_blobs_checked=blobs,
                      private_policy_configured=bool(policy),review_scope=scope,
                      release_eligible=False,privacy_release_eligible=False,publication_authorized=False,
                      owner_approval_verified=False,approval_prepared=False,
                      public_source_eligible=args.public_source and not scanner.findings)
        if review and not scanner.findings:
            # A moving checkout cannot authorize a previously scanned tree.
            if git(args.repo,'rev-parse','HEAD').decode().strip()!=head or git(args.repo,'status','--porcelain','--untracked-files=no'):
                raise ValueError('Release checkout changed during review')
            if args.prepare_approval:
                release_approval.prepare(args.repo,args.prepare_approval,head,scope,args.target)
                report['approval_prepared']=True
            else:
                release_approval.verify(args.repo,args.approval,args.signature,head,scope,args.target)
                report['owner_approval_verified']=True
                # This is ONLY the privacy gate, not signing or publishing admission.
                report['privacy_release_eligible']=report['release_eligible']=True
        print(json.dumps(report,indent=2))
        return int(bool(scanner.findings))
    except Exception:
        # Private terms, subprocess output and filesystem paths must never enter public logs.
        print(json.dumps({'status':'BLOCKED','release_eligible':False,'privacy_release_eligible':False,'publication_authorized':False,'owner_approval_verified':False,'public_source_eligible':False,'reason':'missing, invalid or uninspectable input'}))
        return 2


if __name__=='__main__':
    sys.exit(main())
