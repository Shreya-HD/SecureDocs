
import base64
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from dotenv import load_dotenv


load_dotenv()

MAGIC = b"SDEMS1"
NONCE_SIZE = 12
KEY_SIZE = 32
TAG_SIZE = 16


def get_encryption_key() -> bytes:
    encoded_key = os.getenv("EVIDENCE_ENCRYPTION_KEY")

    if not encoded_key:
        raise RuntimeError("Evidence encryption key is missing.")

    try:
        key = base64.urlsafe_b64decode(
            encoded_key + "=" * (-len(encoded_key) % 4)
        )
    except Exception as error:
        raise RuntimeError("Evidence encryption key is invalid.") from error

    if len(key) != KEY_SIZE:
        raise RuntimeError("Evidence encryption key must be 32 bytes.")

    return key


def encrypt_evidence(plaintext: bytes) -> bytes:
    key = get_encryption_key()
    nonce = secrets.token_bytes(NONCE_SIZE)

    aes = AESGCM(key)
    ciphertext = aes.encrypt(nonce, plaintext, MAGIC)

    return MAGIC + nonce + ciphertext


def decrypt_evidence(encrypted_data: bytes) -> bytes:
    key = get_encryption_key()

    minimum_size = len(MAGIC) + NONCE_SIZE + TAG_SIZE

    if len(encrypted_data) < minimum_size:
        raise ValueError("Encrypted evidence file is invalid or incomplete.")

    if not encrypted_data.startswith(MAGIC):
        raise ValueError("File is not in the SDEMS encrypted format.")

    nonce_start = len(MAGIC)
    nonce_end = nonce_start + NONCE_SIZE

    nonce = encrypted_data[nonce_start:nonce_end]
    ciphertext = encrypted_data[nonce_end:]

    aes = AESGCM(key)

    return aes.decrypt(nonce, ciphertext, MAGIC)
from pathlib import Path


def is_encrypted(data: bytes) -> bool:
    return data.startswith(MAGIC)


def read_evidence_plaintext(file_path: Path) -> bytes:
    """
    Read encrypted evidence by decrypting it.
    Continue supporting existing plaintext evidence files.
    """
    stored_data = file_path.read_bytes()

    if is_encrypted(stored_data):
        return decrypt_evidence(stored_data)

    # Backward compatibility for evidence uploaded before encryption.
    return stored_data