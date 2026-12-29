"""Fixed ViT-S/16 for one crop at a time. Only the weight downloader uses HTTP."""
import hashlib
import os
from pathlib import Path
import tempfile
import threading

import numpy as np
from scipy.special import erf, expit, softmax
from safetensors.numpy import load_file
from threadpoolctl import threadpool_limits

VISION_REV = "ac6ee457bea904a373065754107451793b56db00"
WEIGHTS = "model.safetensors"
FILES = {
    WEIGHTS: ("https://huggingface.co/buildborderless/CommunityForensics-DeepfakeDet-ViT/resolve/" +
              VISION_REV + "/" + WEIGHTS, "275ba982236ddd6afddf7131f8133e89f537574b964cf8fa5825b4956d741692")
}
CACHE = Path(os.getenv("FRAMECHECK_CACHE", Path.home()/".cache"/"framecheck-v2"))
lock = threading.Lock()


def asset(name):
    url, expected = FILES[name]
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE/name
    with lock:
        if path.exists():
            with path.open("rb") as src:
                if hashlib.file_digest(src, "sha256").hexdigest() == expected:
                    return path
        with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as out:
            tmp = Path(out.name)
        try:
            import requests
            digest = hashlib.sha256()
            with requests.get(url, stream=True, timeout=(10, 40)) as response, tmp.open("wb") as out:
                response.raise_for_status()
                for part in response.iter_content(1024 * 256):
                    if out.tell()+len(part)>100_000_000:
                        raise ValueError("Unexpected model size")
                    digest.update(part)
                    out.write(part)
            if digest.hexdigest() != expected:
                raise ValueError("The downloaded model failed verification")
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    return path



def session():
    return load_file(str(asset(WEIGHTS)))


def prepare(crop):
    x = np.asarray(crop.convert("RGB"), dtype=np.float32) / np.float32(255)
    if x.shape != (384, 384, 3):
        raise ValueError("Bad model input")
    x -= np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
    x /= np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
    return x


def forward(w, x):
    def linear(x, name):
        return x @ w[name+".weight"].T + w[name+".bias"]

    def norm(x, name):
        centered = x - x.mean(-1,keepdims=True)
        scale = np.sqrt((centered**2).mean(-1,keepdims=True) + np.float32(1e-6))
        return centered / scale * w[name+".weight"] + w[name+".bias"]

    # Exactly the non-overlapping 16x16 patch projection in the pinned checkpoint.
    patches = x.reshape(24,16,24,16,3).transpose(0,2,4,1,3).reshape(576,-1)
    root = "vit.embeddings."
    projection = root + "patch_embeddings.projection."
    x = patches @ w[projection+"weight"].reshape(384,-1).T + w[projection+"bias"]
    x = np.concatenate([w[root+"cls_token"][0], x]) + w[root+"position_embeddings"][0]
    for layer in range(12):
        base = f"vit.encoder.layer.{layer}."
        z = norm(x,base+"layernorm_before")
        q,k,v = (linear(z,base+"attention.attention."+name).reshape(577,6,64).transpose(1,0,2)
                 for name in ("query","key","value"))
        a = softmax((q @ k.transpose(0,2,1)) / 8, axis=-1)
        context = (a @ v).transpose(1,0,2).reshape(577,384)
        x = x + linear(context,base+"attention.output.dense")
        ff = linear(norm(x,base+"layernorm_after"),base+"intermediate.dense")
        gelu = 0.5 * ff * (1 + erf(ff / np.float32(2**0.5)))
        x = x + linear(gelu,base+"output.dense")
    return linear(norm(x[:1],"vit.layernorm"),"classifier").item()


def score(model, crop):
    with lock, threadpool_limits(limits=2, user_api="blas"):
        logit = forward(model,prepare(crop))
    if not np.isfinite(logit):
        raise ValueError("Nonfinite score")
    return float(expit(logit))


if __name__ == "__main__":
    print("Verified", asset(WEIGHTS))

# Separate, optional checks. No upload data is included in download requests.
for name, repo, revision, filename, digest in (
    ("face.onnx","opencv/face_detection_yunet","3cc26e7f1014a5ee5d74a42acee58bafc9d0a310",
     "face_detection_yunet_2023mar.onnx","8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
    ("second.onnx","prithivMLmods/AI-vs-Deepfake-vs-Real-ONNX","8a3d50ffa59655423ccaa7d2b3270cba20921cef",
     "onnx/model_quantized.onnx","963928272f1cb828a7ce6c39a5975d7c661e27dfbd6e8b96eea74de406fe9f53"),
    ("aasist.onnx","SpeechAntiSpoofingBenchmarks/AASIST","7953a1ef6af1e077b8744a26709a4c39572cae5c",
     "aasist.onnx","130e536266b7c537f9a13029e1612a9f392fd1cc827783683b6d1c062a3db5e1"),
    ("origin.onnx","onnx-community/ai-source-detector-ONNX","9a1c4127b96f6b76e7674c01af2642bf248e5950",
     "onnx/model_quantized.onnx","d4f79e8e6d76ae4a42e9bdebdd7321e746706060148136a2e52edf5121516226"),
):
    FILES[name]=(f"https://huggingface.co/{repo}/resolve/{revision}/{filename}",digest)
