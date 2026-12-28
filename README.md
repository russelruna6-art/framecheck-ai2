# Framecheck V2

Standalone Streamlit preview for visual screening with optional spoken summaries. This is an experimental frame classifier. It cannot authenticate a video.

## Community Cloud
- Branch `main`
- Entrypoint `streamlit_app.py`
- Python 3.12
- Use a new app URL. No API keys are required.

The app uses the requirements file beside its entrypoint. The first scan downloads a pinned, SHA-256 checked 87 MB [CommunityForensics image model](https://huggingface.co/buildborderless/CommunityForensics-DeepfakeDet-ViT/tree/ac6ee457bea904a373065754107451793b56db00) to the server. Images are processed on that server. An English speech voice must be installed on the viewer's device.

## What the preview measures

At most 12 sampled centre crops per clip are analysed. A score over 0.50 flags an individual crop. These scores are uncalibrated on video. They do not prove that a video is real or fake. An encoder tag may reflect an export step. Whole-video motion, audio, facial manipulation, lip sync and authenticated source checks have not been validated. Use non-sensitive test files only.

## Developer checks
From the repository root in a fresh Python 3.12 environment run

    python -m pip install -r requirements.txt
    python -m unittest discover -s . -v
    python -m streamlit run streamlit_app.py

The tests generate their own clips. No research checkpoints or media from outside this folder are needed.
