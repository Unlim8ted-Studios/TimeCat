"""Indexed, compressed audio with per-entry authenticated encryption."""
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
from functools import lru_cache

MAGIC=b'TCAT-AUDIO\x01'


def pack(directory, destination, key, encoder="ffmpeg"):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    cipher=AESGCM(key);index={};payload=io.BytesIO()
    for path in sorted(Path(directory).rglob("*")):
        if path.suffix.lower() not in (".wav",".ogg",".mp3",".flac"):continue
        if path.name in index:raise ValueError('Duplicate audio filename: '+path.name)
        encoded=subprocess.run([encoder,"-v","error","-i",str(path),"-c:a","libvorbis","-q:a","5","-f","ogg","pipe:1"],check=True,capture_output=True).stdout
        nonce=os.urandom(12);associated=(path.name+":ogg").encode()
        encrypted=cipher.encrypt(nonce,encoded,associated)
        index[path.name]={"offset":payload.tell(),"size":len(encrypted),"nonce":nonce.hex(),"codec":"ogg"}
        payload.write(encrypted)
    header=json.dumps(index,sort_keys=True,separators=(",",":")).encode()
    Path(destination).write_bytes(MAGIC+struct.pack("<I",len(header))+header+payload.getvalue())
    return index


class Archive:
    def __init__(self,path,key):
        self.path=Path(path);self.key=key
        with self.path.open("rb") as stream:
            if stream.read(len(MAGIC))!=MAGIC:raise ValueError("Not a TimeCat audio archive")
            size=struct.unpack("<I",stream.read(4))[0]
            if size>4*1024*1024:raise ValueError("Invalid audio index")
            self.index=json.loads(stream.read(size));self.offset=stream.tell()

    def read(self,name):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        entry=self.index[name]
        if entry["offset"]<0 or entry["size"]<16:raise ValueError("Invalid audio entry")
        with self.path.open("rb") as stream:
            stream.seek(self.offset+entry["offset"]);encrypted=stream.read(entry["size"])
        return AESGCM(self.key).decrypt(bytes.fromhex(entry["nonce"]),encrypted,(name+":"+entry["codec"]).encode())


def official_audio(name):
    from engine.content.native import release_manifest
    from engine.content.files import install_root
    if not release_manifest():return None
    from _release_manifest import AUDIO_KEY
    path=install_root()/"audio.tcat";stamp=path.stat()
    archive=_official_archive(str(path),stamp.st_mtime_ns,stamp.st_size,bytes(AUDIO_KEY))
    return archive.read(name) if name in archive.index else None


@lru_cache(maxsize=4)
def _official_archive(path,mtime,size,key):
    from engine.content.native import verified_path
    return Archive(verified_path("audio.tcat"),key)
