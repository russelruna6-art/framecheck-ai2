"""Shared video limits for the upload form and decoder."""

MAX_UPLOAD_MB = 200
MAX_DURATION_MINUTES = 30


def validate_size(size_bytes):
    if not 0 < size_bytes <= MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f"Choose a nonempty video up to {MAX_UPLOAD_MB} MB.")


def validate_duration(seconds):
    if not 0 < seconds <= MAX_DURATION_MINUTES * 60:
        raise ValueError(f"Use a clip with a readable duration of up to {MAX_DURATION_MINUTES} minutes.")
