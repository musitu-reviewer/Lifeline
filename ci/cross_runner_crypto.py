"""Bounded, authenticated envelope for disposable synthetic recovery only.

X25519 ephemeral sender / recipient agreement, HKDF-SHA256 key derivation,
AES-256-GCM payload authentication. The recipient private key never leaves
its runner. AAD binds the exact repository, commit, run and recipient nonce.
"""
import hashlib,json,os,re
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey,X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MAX_PAYLOAD=256*1024*1024
def require(v,m):
    if not v:raise ValueError(m)
def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
def checked_context(c):
    require(isinstance(c,dict) and set(c)=={"repository","commit","run","attempt","recipient_nonce"},"Exact recovery context required")
    require(c["repository"]=="musitu-reviewer/Lifeline" and all(isinstance(c[k],str) for k in c),"Unexpected recovery repository")
    require(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})",c["commit"]) and re.fullmatch(r"[1-9][0-9]*",c["run"]) and re.fullmatch(r"[1-9][0-9]*",c["attempt"]) and re.fullmatch(r"[0-9a-f]{32}",c["recipient_nonce"]),"Invalid recovery identity")
    return dict(c)
def public_bytes(key):
    return key.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
def generate_recipient():
    private=X25519PrivateKey.generate()
    raw=private.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption())
    return raw,public_bytes(private.public_key())
def derive(private,public,salt,header):
    return HKDF(algorithm=hashes.SHA256(),length=32,salt=salt,info=b"LIFELINE synthetic cross-runner recovery v1\0"+canonical(header)).derive(private.exchange(X25519PublicKey.from_public_bytes(public)))
def seal(recipient_public,context,payload):
    c=checked_context(context)
    require(isinstance(recipient_public,bytes) and len(recipient_public)==32,"Invalid recipient public key")
    require(isinstance(payload,bytes) and 0<len(payload)<=MAX_PAYLOAD,"Invalid recovery payload size")
    sender=X25519PrivateKey.generate()
    salt=os.urandom(32);nonce=os.urandom(12)
    header={"version":1,"context":c,"recipient_public_sha256":hashlib.sha256(recipient_public).hexdigest(),
            "sender_public":public_bytes(sender.public_key()).hex(),"salt":salt.hex(),"nonce":nonce.hex()}
    key=derive(sender,recipient_public,salt,header)
    return header,AESGCM(key).encrypt(nonce,payload,canonical(header))
def unseal(recipient_private,context,header,ciphertext):
    c=checked_context(context)
    require(isinstance(recipient_private,bytes) and len(recipient_private)==32,"Invalid recipient private key")
    require(isinstance(header,dict) and set(header)=={"version","context","recipient_public_sha256","sender_public","salt","nonce"} and type(header["version"]) is int and header["version"]==1 and header["context"]==c,"Recovery envelope context mismatch")
    require(isinstance(ciphertext,bytes) and 16<len(ciphertext)<=MAX_PAYLOAD+16,"Invalid ciphertext size")
    private=X25519PrivateKey.from_private_bytes(recipient_private)
    require(header["recipient_public_sha256"]==hashlib.sha256(public_bytes(private.public_key())).hexdigest(),"Recovery recipient mismatch")
    for name,length in (("sender_public",64),("salt",64),("nonce",24)):
        require(isinstance(header[name],str) and re.fullmatch(r"[0-9a-f]{"+str(length)+"}",header[name]),"Malformed envelope header")
    salt=bytes.fromhex(header["salt"]);nonce=bytes.fromhex(header["nonce"])
    key=derive(private,bytes.fromhex(header["sender_public"]),salt,header)
    try:return AESGCM(key).decrypt(nonce,ciphertext,canonical(header))
    except InvalidTag:raise ValueError("Recovery authentication failed") from None
